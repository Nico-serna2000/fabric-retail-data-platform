"""Create a V9 observability editable PBIR report in Fabric using an existing report as shell.
Requires authenticated Fabric CLI (fab), Python 3.10+, and no external packages.
"""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
from urllib.parse import urlparse

WORKSPACE = 'Retail Data Platform'
SOURCE_CANDIDATES = (
    'RP_Retail_Intelligence_Executive_V8',
    'RP_Retail_Intelligence_Executive_V7',
    'RP_Retail_Intelligence_Executive_V6',
    'RP_Retail_Intelligence_Executive_V5',
    'RP_Retail_Intelligence_Executive_V4',
    'RP_Retail_Intelligence_Executive_V3',
    'RP_Retail_Intelligence_Executive_V2',
    'RP_Retail_Intelligence_Portfolio',
    'RP_Retail_Intelligence',
)
TARGET = 'RP_Retail_Intelligence_Executive_V9'
ROOT = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/'
NAVY = '#152C42'
TEAL = '#087F78'
BLUE = '#396D9B'
INK = '#173042'
MUTED = '#667788'
BG = '#F1F4F7'
WHITE = '#FFFFFF'
EDGE = '#DDE6EE'
SOFT = '#EAF2F7'
GOLD = '#A37B20'
CORAL = '#B34D43'
LIGHT_TEAL = '#E7F5F6'
LIGHT_BLUE = '#EEF5FE'
LIGHT_GOLD = '#FFF6E6'
LIGHT_RED = '#FFF1F0'
LIGHT_GREEN = '#EFFAF4'
W, H = 1440, 810


def ident(s):
    return hashlib.sha256(s.encode()).hexdigest()[:20]


def expr(value):
    if isinstance(value, bool):
        s = str(value).lower()
    elif isinstance(value, (int, float)):
        s = f'{value}D'
    else:
        s = "'" + value.replace("'", "''") + "'"
    return {'expr': {'Literal': {'Value': s}}}


def color(s):
    return {'solid': {'color': expr(s)}}


def obj(**p):
    return [{'properties': p}]


def cardobj(**p):
    return [{'properties': p, 'selector': {'id': 'default'}}]


def field(table, name, measure=False):
    return {'Measure' if measure else 'Column': {'Expression': {'SourceRef': {'Entity': table}}, 'Property': name}}


def proj(table, name, measure=False):
    return {'field': field(table, name, measure), 'queryRef': f'{table}.{name}', 'nativeQueryRef': name}


def m(name):
    return proj('fact_sales', name, True)


def c(table, name):
    return proj(table, name)


def frame(title=None, fill=WHITE, border=True, pad=10):
    out = {
        'background': obj(show=expr(True), color=color(fill), transparency=expr(0)),
        'border': obj(show=expr(border), color=color(EDGE)),
        'padding': obj(**{a: expr(pad) for a in ('top', 'bottom', 'left', 'right')})
    }
    if title:
        out['title'] = obj(show=expr(True), text=expr(title), fontSize=expr(14), fontColor=color(INK))
    else:
        out['title'] = obj(show=expr(False))
    return out


def top_filter(key, category, n):
    col = category['field']['Column']
    table = col['Expression']['SourceRef']['Entity']
    prop = col['Property']
    source = lambda alias, name: {'Name': alias, 'Entity': name, 'Type': 0}
    column = lambda alias, name: {'Column': {'Expression': {'SourceRef': {'Source': alias}}, 'Property': name}}
    group = column('d', prop)
    sq = {
        'Version': 2,
        'From': [source('d', table), source('f', 'fact_sales')],
        'Select': [dict(group, Name='field')],
        'OrderBy': [{'Direction': 2, 'Expression': {'Aggregation': {'Expression': column('f', 'line_amount_gbp'), 'Function': 0}}}],
        'Top': n
    }
    return {
        'name': ident('filter:' + key),
        'field': category['field'],
        'type': 'TopN',
        'howCreated': 'User',
        'filter': {
            'Version': 2,
            'From': [
                {'Name': 'subquery', 'Expression': {'Subquery': {'Query': sq}}, 'Type': 2},
                source('d', table)
            ],
            'Where': [{'Condition': {'In': {'Expressions': [group], 'Table': {'SourceRef': {'Source': 'subquery'}}}}}]
        }
    }


def nonblank(table, col, key):
    left = {'Column': {'Expression': {'SourceRef': {'Source': 'd'}}, 'Property': col}}
    return {'name': ident('nonblank:'+key), 'field': field(table,col), 'type':'Advanced',
            'filter': {'Version':2,'From':[{'Name':'d','Entity':table,'Type':0}],
                       'Where':[{'Condition':{'Not':{'Expression':{'Comparison':{'ComparisonKind':0,
                        'Left':left,'Right':{'Literal':{'Value':'null'}}}}}}}]}, 'howCreated':'User'}


def dataset_period():
    # The UCI snapshot is 1 Dec 2010 through 9 Dec 2011, inclusive.
    left={'Column':{'Expression':{'SourceRef':{'Source':'d'}},'Property':'invoice_date'}}
    def comparison(kind,date):
        return {'Comparison':{'ComparisonKind':kind,'Left':left,'Right':{'Literal':{'Value':"datetime'"+date+"T00:00:00'"}}}}
    return {'name':ident('dataset_period'),'field':field('dim_date','invoice_date'),'type':'Advanced','howCreated':'User',
            'filter':{'Version':2,'From':[{'Name':'d','Entity':'dim_date','Type':0}],
                      'Where':[{'Condition':{'And':{'Left':comparison(2,'2010-12-01'),'Right':comparison(3,'2011-12-10')}}}]}}


def positive_sales():
    # A cancellation ratio is not meaningful when gross sales are zero.
    left={'Measure':{'Expression':{'SourceRef':{'Source':'f'}},'Property':'Gross Sales'}}
    return {'name':ident('positive_sales'),'field':field('fact_sales','Gross Sales',True),'type':'Advanced','howCreated':'User',
            'filter':{'Version':2,'From':[{'Name':'f','Entity':'fact_sales','Type':0}],
                      'Where':[{'Condition':{'Comparison':{'ComparisonKind':1,'Left':left,'Right':{'Literal':{'Value':'0D'}}}}}]}}


def chromeless(fill=BG, pad=0, border=False):
    out=frame(fill=fill,border=border,pad=pad)
    out['visualHeader']=obj(show=expr(False))
    return out


class Page:
    def __init__(self,name):
        self.name=name; self.id=ident('page:'+name); self.visuals=[]; self.interactions=[]
        self.keys={}; self.text_specs=[]; self.filters=[]

    def add(self,key,kind,x,y,w,h,roles=None,objects=None,container=None,sort=None):
        name=ident(self.name+':'+key); z=1000*(len(self.visuals)+1)
        v={'visualType':kind,'visualContainerObjects':container or frame()}
        if roles:
            v['query']={'queryState':{k:{'projections':p} for k,p in roles.items()}}
            if sort: v['query']['sortDefinition']={'sort':[{'field':sort[0]['field'],'direction':sort[1]}],'isDefaultSort':False}
        if objects: v['objects']=objects
        item={'$schema':ROOT+'visualContainer/2.9.0/schema.json','name':name,
              'position':{'x':x,'y':y,'width':w,'height':h,'z':z,'tabOrder':z},'visual':v}
        self.visuals.append(item); self.keys[key]=name
        return item

    def text(self,key,x,y,w,h,lines,fill=BG,border=False,pad=6,align='left'):
        paragraphs=[]
        for text,size,fg,heavy in lines:
            paragraphs.append({'textRuns':[{'value':text,'textStyle':{'fontFamily':'Segoe UI Semibold' if heavy else 'Segoe UI','fontSize':f'{size}px','color':fg}}], 'horizontalTextAlignment':align})
        self.text_specs.append((key,w,h,lines,pad))
        return self.add(key,'textbox',x,y,w,h,objects={'general':obj(paragraphs=paragraphs)},container=chromeless(fill,pad,border))

    def button(self,key,label,x,y,w,h,action,dest=None,active=False):
        link={'show':expr(True),'type':expr(action)}
        if dest: link['navigationSection']=expr(dest)
        fill=TEAL if active else NAVY
        objects={
            'text':obj(show=expr(True))+cardobj(text=expr(label),fontSize=expr(11),fontColor=color(WHITE),horizontalAlignment=expr('center'),verticalAlignment=expr('middle')),
            'icon':obj(show=expr(False)),
            'fill':obj(show=expr(True))+cardobj(fillColor=color(fill)),
            'outline':obj(show=expr(False)),
            'shape':obj(tileShape=expr('rectangleRounded'),roundEdge={'expr':{'Literal':{'Value':'8L'}}})+cardobj(tileShape=expr('rectangleRounded'))}
        container=chromeless(BG,0,False)
        container['background']=obj(show=expr(False)); container['visualLink']=obj(**link)
        it=self.add(key,'actionButton',x,y,w,h,objects=objects,container=container)
        it['howCreated']='InsertVisualButton'; it['visual']['drillFilterOtherVisuals']=True

    def shape(self,key,x,y,w,h,fill,kind='rectangle'):
        container=chromeless(BG,0,False)
        container['background']=obj(show=expr(False))
        objects={'shape':obj(tileShape=expr(kind)),
                 'fill':cardobj(fillColor=color(fill),transparency=expr(0)),
                 'outline':cardobj(show=expr(False)),
                 'text':obj(show=expr(False))}
        return self.add(key,'shape',x,y,w,h,objects=objects,container=container)

    def header(self,title,subtitle,other_label,other_page):
        self.text('header',20,16,1020,80,[(title,26,WHITE,True),(subtitle,13,'#C6DAE6',False)],NAVY,False,7)
        self.button('navigate',other_label,1060,26,360,48,'PageNavigation',other_page)

    def footer(self,label):
        self.text('footer',20,778,1400,22,[(label,11,MUTED,False)],BG,False,0)

    def card(self,key,measure,x,y,w,h=104,label=None,accent=INK,fill=WHITE, size=30,table='fact_sales',decimals=None):
        units=1000000 if measure in ('Net Transaction Amount','Gross Sales','Cancellations') else 1
        precision=2 if units==1000000 or measure=='Cancellation Rate' else 0
        if decimals is not None: precision=decimals
        projection=proj(table,measure,True)
        if label:
            projection['displayName']=label; projection['nativeQueryRef']=label
        objects={'value':cardobj(fontSize=expr(size),fontColor=color(accent),fontFamily=expr('Segoe UI Semibold'),labelDisplayUnits=expr(units),labelPrecision={'expr':{'Literal':{'Value':f'{precision}L'}}}),
                 'label':cardobj(fontSize=expr(12),fontColor=color(MUTED)),
                 'padding':cardobj(paddingUniform=expr(8)), 'layout':cardobj(paddingUniform=expr(0))}
        container=frame(border=True,pad=4,fill=fill)
        container['visualHeader']=obj(show=expr(False))
        self.add(key,'cardVisual',x,y,w,h,roles={'Data':[projection]},objects=objects,container=container)

    def slicer(self,key,title,table,col,x,y,w,h,mode='Basic',search=False,blank=True):
        objects={'data':obj(mode=expr(mode)),
                 'header':obj(show=expr(False)),
                 'items':obj(textSize=expr(11),fontColor=color(INK),padding=expr(2)),
                 'searchBox':obj(show=expr(search))}
        if mode=='Basic': objects['selection']=obj(singleSelect=expr(False),selectAllCheckboxEnabled=expr(False),multiSelectWithCtrl=expr(False))
        container=frame(title,pad=8)
        container['subTitle']=obj(show=expr(False))
        item=self.add(key,'slicer',x,y,w,h,roles={'Values':[c(table,col)]},objects=objects,container=container)
        if blank: item['filterConfig']={'filters':[nonblank(table,col,key)]}

    def chart(self,key,title,kind,category,measure,x,y,w,h,descending=False,series=None,top=None,accent=TEAL,units=1000,precision=0,labels=False,axis_title=False,fill=WHITE,tooltips=()):
        categories = category if isinstance(category,list) else [category]
        if len(categories)>1: categories = [dict(cat,active=True) for cat in categories]
        roles={'Category':categories,'Y':[measure]}
        if tooltips: roles['Tooltips']=[m(t) for t in tooltips]
        if series: roles['Series']=[series]
        objects={'categoryAxis':obj(fontSize=expr(11),showAxisTitle=expr(axis_title),axisType=expr('Categorical')),
                 'valueAxis':obj(fontSize=expr(10),showAxisTitle=expr(False),labelDisplayUnits=expr(units),labelPrecision={'expr':{'Literal':{'Value':f'{precision}L'}}})}
        if not series: objects['dataPoint']=obj(fill=color(accent),defaultColor=color(accent))
        else: objects['legend']=obj(show=expr(True),fontSize=expr(11),showTitle=expr(False))
        if kind=='lineChart': objects['lineStyles']=obj(strokeWidth=expr(2.5),lineChartType=expr('linear'),showMarker=expr(True),markerShape=expr('circle'),markerSize=expr(5),markerColor=color(accent))
        if labels: objects['labels']=obj(show=expr(True),fontSize=expr(11),labelDisplayUnits=expr(units),labelPrecision={'expr':{'Literal':{'Value':f'{precision}L'}}})
        container=frame(title,pad=10,fill=fill)
        container['title'][0]['properties']['fontSize']=expr(14)
        container['subTitle']=obj(show=expr(False))
        container['visualTooltip']=obj(show=expr(True))
        item=self.add(key,kind,x,y,w,h,roles=roles,objects=objects,container=container,sort=(measure,'Descending') if descending else (categories[0],'Ascending'))
        if len(categories)>1:
            item['visual']['query']['sortDefinition']['sort']=[{'field':cat['field'],'direction':'Ascending'} for cat in categories]
        if top: item['filterConfig']={'filters':[top_filter(key,categories[0],top)]}

    def interaction(self,source,target,mode):
        self.interactions.append({'source':self.keys[source],'target':self.keys[target],'type':mode})

    def parts(self):
        root=f'definition/pages/{self.id}'
        pg={'$schema':ROOT+'page/2.1.0/schema.json','name':self.id,'displayName':self.name,'displayOption':'FitToPage','width':W,'height':H,
            'objects':{'background':obj(color=color(BG),transparency=expr(0))}}
        if self.interactions: pg['visualInteractions']=self.interactions
        if self.filters: pg['filterConfig']={'filters':self.filters}
        yield root+'/page.json',pg
        for v in self.visuals: yield root+'/visuals/'+v['name']+'/visual.json',v


def pages():
    p=Page('Business overview'); q=Page('Data platform'); r=Page('Platform observability')
    p.header('Retail intelligence','01  /  Business overview    |    Online retail, Dec 2010 to Dec 2011    |    GBP','02  Data platform  ›',q.id)
    p.text('filter_title',20,112,252,32,[('Explore the data',17,INK,True)],BG,False,0)
    p.filters.append(dataset_period())
    p.slicer('date','Date range','dim_date','invoice_date',20,150,252,112,'Between',blank=False)
    p.slicer('market','Country / market','dim_country','country',20,274,252,244,'Basic',search=True)
    # Native button slicer: no custom visuals or external dependencies.
    customer=p.add('customer','advancedSlicerVisual',20,530,252,142,
        roles={'Values':[c('dim_customer','customer_type')]},container=frame('Customer type',pad=8))
    customer['filterConfig']={'filters':[nonblank('dim_customer','customer_type','customer')]}
    p.button('reset','Reset filters',20,686,252,44,'ClearAllSlicers',active=True)
    p.text('guide',20,738,252,32,[('Click a chart again to deselect.',11,MUTED,False)],BG,False,0)
    p.text('summary_heading',292,112,1128,32,[('Sales performance  /  Gross to net',18,INK,True)],BG,False,0)
    for i,(key,measure,accent,fill,label) in enumerate([
        ('gross','Gross Sales',TEAL,WHITE,'Gross sales'),
        ('cancel_value','Cancellations',CORAL,WHITE,'Cancelled value'),
        ('net','Net Transaction Amount',TEAL,LIGHT_TEAL,'Net transaction value'),
        ('cancel','Cancellation Rate',CORAL,WHITE,'Cancellation rate')]):
        p.card(key,measure,292+i*285,150,273,104,label=label,accent=accent,fill=fill,size=28)
    # Two levels of existing calendar columns, active and ordered year then month.
    calendar=[c('dim_date','year'),c('dim_date','month')]
    p.chart('trend','Monthly net transaction value (GBP)','clusteredColumnChart',calendar,m('Net Transaction Amount'),292,270,696,258,units=1000000,precision=1,accent=TEAL,tooltips=('Gross Sales','Cancellations','Sales Orders','Unique Customers'))
    p.chart('markets','Top 5 markets by net value','clusteredBarChart',c('dim_country','country'),m('Net Transaction Amount'),1002,270,418,258,descending=True,top=5,units=1000000,precision=2,labels=True,accent=BLUE,tooltips=('Gross Sales','Sales Orders','Unique Customers','Cancellation Rate'))
    p.chart('segment','Net value by customer type','clusteredBarChart',c('dim_customer','customer_type'),m('Net Transaction Amount'),292,544,340,218,descending=True,units=1000000,precision=2,labels=True,accent=BLUE,tooltips=('Sales Orders','Gross Sales','Cancellation Rate'))
    p.chart('cancellations','Monthly cancellation rate (%)','lineChart',calendar,m('Cancellation Rate'),646,544,486,218,units=1,precision=0,accent=CORAL,tooltips=('Cancellations','Gross Sales','Net Transaction Amount'))
    p.visuals[-1]['filterConfig']={'filters':[positive_sales()]}
    p.card('orders','Sales Orders',1146,544,274,102,label='Sales orders',accent=INK)
    p.card('clients','Unique Customers',1146,660,274,102,label='Identified customers',accent=INK)
    p.footer('Click a chart to explore.  |  Cancellation rate = absolute cancelled value / gross sales.  |  Dec 2011 is partial (9 days).  |  Nicolás Serna Prieto')
    charts=['trend','markets','segment','cancellations']; cards=['net','orders','clients','cancel','gross','cancel_value']; slicers=['date','market','customer']
    for src in slicers+charts:
        for dst in cards+charts+slicers:
            if src!=dst:
                # Preserve all periods in both timelines when clicking the other;
                # geographic and customer selections still filter the timelines.
                mode='NoFilter' if dst in slicers or (src in ('trend','cancellations') and dst in ('trend','cancellations')) else 'DataFilter'
                p.interaction(src,dst,mode)

    q.text('header',20,16,1020,80,[('From source to insight',26,WHITE,True),('02 / Data platform  |  Verified historical execution, 11 Dec 2026',13,'#C6DAE6',False)],NAVY,False,7)
    q.button('navigate','‹ 01 Business',1060,26,174,48,'PageNavigation',p.id)
    q.button('observability','03 Observability ›',1246,26,174,48,'PageNavigation',r.id,active=True)
    q.text('flow_title',20,110,1400,32,[('01  |  From raw data to business insights',18,INK,True)],BG,False,0)
    stages=[('01  BRONZE','541,909','Raw rows','CSV to Delta', '#94602E', '#F9F1E8'),
            ('02  SILVER','536,639','Validated rows','PySpark quality rules',TEAL,'#E8F4F2'),
            ('03  GOLD','536,639','Warehouse rows','T-SQL star schema','#997018','#F9F3E4'),
            ('04  SERVING','5 tables','Business data model','Direct Lake / Power BI',BLUE,'#EAF1F8')]
    for i,(name,value,detail,tech,fc,bg) in enumerate(stages):
        x=20+i*354
        q.text('stage'+str(i),x,152,324,140,[(name,15,fc,True),(value,30,INK,True),(detail,15,INK,False),(tech,13,MUTED,False)],bg,True,8)
        if i<3: q.shape('arrow'+str(i),x+328,211,22,18,'#8DA4B5','arrow')
    q.text('quality_heading',20,306,1400,32,[('02  |  Data quality and reconciliation',18,INK,True)],BG,False,0)
    for i,(key,label,value,detail,accent) in enumerate([
        ('accepted','Acceptance rate','99.03%','536,639 of 541,909 rows',TEAL),
        ('duplicates','Duplicates removed','5,268','Exact-match rule',GOLD),
        ('rejects','Quarantined rows','2','Invalid records isolated',CORAL),
        ('diff','Unreconciled rows','0','Silver and Gold matched',TEAL)]):
        q.text(key,20+i*354,346,338,112,[(label,15,MUTED,False),(value,29,accent,True),(detail,14,INK,False)],WHITE,True,8)
    q.text('quality_note',20,468,1400,32,[('All 541,909 source rows accounted for.  |  Silver and Gold amount matched exactly: £9,748,131.0740.',14,MUTED,False)],BG,False,0)
    q.text('execution_heading',20,510,814,32,[('03  |  Pipeline execution',18,INK,True)],BG,False,0)
    q.text('manual_result',20,548,400,82,[('Manual run  •  SUCCESS',13,TEAL,True),('5 / 5 activities',26,TEAL,True)],LIGHT_TEAL,True,6)
    q.text('api_result',434,548,400,82,[('API run  •  COMPLETED',13,BLUE,True),('4m 58s',26,INK,True)],'#EAF1F8',True,6)
    durations=[('Ingest Bronze',58,'#94602E'),('Wait for Spark',62,'#7890A4'),('Validate Silver',110,TEAL),('Sync SQL endpoint',8,'#7890A4'),('Refresh Gold',19,'#997018')]
    for i,(label,sec,fc) in enumerate(durations):
        y=638+i*26
        q.text('time_label'+str(i),20,y,188,25,[(label,13,INK,False)],BG,False,0)
        q.shape('bar'+str(i),220,y+5,round(495*sec/110),15,fc)
        q.text('time_value'+str(i),734,y,100,25,[(str(sec)+' s',13,INK,True)],BG,False,0)
    q.text('serving_heading',852,510,568,32,[('04  |  Current model checks',18,INK,True)],BG,False,0)
    q.card('lines','Transaction Lines',852,548,278,108,label='Transaction lines',accent=TEAL)
    q.card('amount','Net Transaction Amount',1142,548,278,108,label='Net transaction value')
    q.text('handling',852,668,568,100,[('Capacity recovery',17,INK,True),('HTTP 430: resource wait and retries.',14,MUTED,False),('REST API + Python confirmed completion.',14,MUTED,False)],WHITE,True,8)
    q.footer('Historical audit and manual activity timings. API duration is from a separate run. Current model cards query Direct Lake.')
    # PAGE 3: actual model measures; no hardcoded operational results.
    runs='audit_pipeline_runs'; audit='audit_data_quality'
    rm=lambda name: proj(runs,name,True)
    r.text('header',20,16,1020,80,[('Platform observability',26,WHITE,True),('03 / Pipeline health, processing time and data quality',13,'#C6DAE6',False)],NAVY,False,7)
    r.button('back','‹ 02 Data platform',1060,26,360,48,'PageNavigation',q.id)
    r.text('runs_heading',20,106,1400,32,[('01  |  Execution health · all synchronized runs',18,INK,True)],BG,False,0)
    for i,(key,measure,label,accent,fill,dp) in enumerate([
        ('total','Total Runs','Total runs',INK,WHITE,0),
        ('completed','Successful Runs','Completed',TEAL,WHITE,0),
        ('failed','Failed Runs','Failed',CORAL,WHITE,0),
        ('rate','Pipeline Success Rate','Success rate',TEAL,LIGHT_TEAL,2),
        ('avg','Average Successful Duration','Avg. successful run (s)',INK,WHITE,1)]):
        r.card(key,measure,20+i*282,144,272,100,label=label,accent=accent,fill=fill,size=28,table=runs,decimals=dp)
    r.chart('history','Duration by execution (seconds, UTC)','clusteredColumnChart',c(runs,'start_time_utc'),rm('Run Duration (s)'),20,258,884,242,series=c(runs,'status'),units=1,precision=0,labels=True)
    r.chart('outcomes','Run outcomes · select to explore','clusteredBarChart',c(runs,'status'),rm('Total Runs'),918,258,502,242,descending=True,units=1,precision=0,labels=True,accent=BLUE)
    # Keep global KPIs and latest quality snapshot stable when exploring runs.
    run_cards=['total','completed','failed','rate','avg']
    quality_cards=['accepted','duplicates','rejected','acceptance','difference','audit_time','sync_time']
    r.text('quality_heading',20,512,1400,32,[('02  |  Data quality · latest recorded audit',18,INK,True)],BG,False,0)
    for i,(key,measure,label,accent,fill,dp) in enumerate([
        ('acceptance','Latest Acceptance Rate','Acceptance rate',TEAL,LIGHT_TEAL,2),
        ('accepted','Latest Accepted Rows','Accepted rows',INK,WHITE,0),
        ('duplicates','Latest Duplicate Rows','Duplicates removed',GOLD,WHITE,0),
        ('rejected','Latest Rejected Rows','Quarantined rows',CORAL,WHITE,0),
        ('difference','Latest Reconciliation Difference','Silver − Gold rows',TEAL,WHITE,0)]):
        r.card(key,measure,20+i*282,550,272,100,label=label,accent=accent,fill=fill,size=28,table=audit,decimals=dp)
    r.card('audit_time','Latest Audit Time',20,662,693,88,label='Latest quality audit (UTC)',accent=INK,size=19,table=audit,decimals=0)
    r.card('sync_time','Last History Sync',727,662,693,88,label='Last history synchronization (UTC)',accent=INK,size=19,table=runs,decimals=0)
    for src in ['history','outcomes']:
        for dst in run_cards+quality_cards+['history','outcomes']:
            if src!=dst:
                r.interaction(src,dst,'DataFilter' if dst in ['history','outcomes'] else 'NoFilter')
    r.footer('Success rate = Completed / (Completed + Failed).  |  Duration includes only available timestamps.  |  History reflects the last successful import, not live API telemetry.')
    return [p,q,r]

def encoded(path, value):
    return {'path': path, 'payload': base64.b64encode(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()).decode(), 'payloadType': 'InlineBase64'}


def generate(base):
    preserved = [copy.deepcopy(p) for p in base if p['path'] in ('definition.pbir', 'definition/report.json', 'definition/version.json') or p['path'].startswith('StaticResources/')]
    required = {'definition.pbir', 'definition/report.json', 'definition/version.json'}
    if not required.issubset({p['path'] for p in preserved}):
        raise RuntimeError('Source report did not return enhanced PBIR. No report was created.')
    pp = pages()
    old_index = next((json.loads(base64.b64decode(p['payload'])) for p in base if p['path'] == 'definition/pages/pages.json'), {})
    preserved.append(encoded('definition/pages/pages.json', {
        '$schema': old_index.get('$schema', ROOT + 'pagesMetadata/1.0.0/schema.json'),
        'pageOrder': [p.id for p in pp],
        'activePageName': pp[0].id
    }))
    for page in pp:
        for path, value in page.parts():
            preserved.append(encoded(path, value))
    return preserved


def validate_layout():
    import math
    pp=pages()
    ids={p.id for p in pp}
    for p in pp:
        names={v['name'] for v in p.visuals}
        assert len(names)==len(p.visuals), 'Duplicate visual IDs'
        for inter in p.interactions:
            assert inter['source'] in names and inter['target'] in names
        for key,w,h,lines,pad in p.text_specs:
            minimum=sum(max(18,math.ceil(size*25/16)) for _,size,_,_ in lines)+2*pad
            assert minimum<=h,(p.name,key,'text height',minimum,h)
        for v in p.visuals:
            link=v['visual'].get('visualContainerObjects',{}).get('visualLink',[])
            if link and 'navigationSection' in link[0]['properties']:
                assert link[0]['properties']['navigationSection']['expr']['Literal']['Value'].strip("'") in ids
        for i, v in enumerate(p.visuals):
            a = v['position']
            assert a['x'] >= 0 and a['y'] >= 0 and a['x'] + a['width'] <= W and a['y'] + a['height'] <= H
            for u in p.visuals[:i]:
                b = u['position']
                assert not (a['x'] < b['x'] + b['width'] and b['x'] < a['x'] + a['width'] and a['y'] < b['y'] + b['height'] and b['y'] < a['y'] + a['height']), (p.name, v['name'], u['name'])
    return sum(len(p.visuals) for p in pp)


def api(path, method='get', body=None):
    if path.startswith('https://'):
        parsed = urlparse(path)
        if parsed.netloc != 'api.fabric.microsoft.com' or not parsed.path.startswith('/v1/'):
            raise RuntimeError('Unexpected Fabric operation URL')
        path = parsed.path[4:] + ('?' + parsed.query if parsed.query else '')
    cmd = [shutil.which('fab') or 'fab', 'api', path, '-X', method, '--show_headers']
    if body:
        cmd += ['-i', str(body)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    try:
        result = json.loads(proc.stdout.lstrip('\ufeff').strip())
    except ValueError:
        raise RuntimeError(f'Fabric CLI response not JSON: {proc.stdout}\n{proc.stderr}')
    if result.get('status_code', 0) >= 400 or proc.returncode:
        raise RuntimeError(json.dumps(result, ensure_ascii=False)[:5000] + '\n' + proc.stderr)
    return result


def complete(r, need_result=False):
    if r['status_code'] != 202:
        return r.get('text')
    hdr = {k.lower(): v for k, v in r.get('headers', {}).items()}
    op = hdr.get('x-ms-operation-id')
    if not op:
        raise RuntimeError('Accepted but no operation id returned; inspect Fabric before retrying.')
    for _ in range(60):
        time.sleep(max(5, int(hdr.get('retry-after', '10'))))
        state = api('operations/' + op)
        hdr = {k.lower(): v for k, v in state.get('headers', {}).items()}
        data = state.get('text', {})
        status = data.get('status', '')
        print('  Operation:', status, flush=True)
        if status == 'Succeeded':
            return api('operations/' + op + '/result').get('text') if need_result else data
        if status in ('Failed', 'Cancelled', 'Canceled'):
            raise RuntimeError(json.dumps(data))
    raise RuntimeError('Operation polling timed out. Check Fabric before retrying.')


def listing(path):
    out = []
    while path:
        data = api(path)['text']
        out += data['value']
        path = data.get('continuationUri')
    return out


def exact(items, name, kind=None):
    found = [i for i in items if i.get('displayName') == name and (kind is None or i.get('type') == kind)]
    if len(found) != 1:
        raise RuntimeError(f'Expected exactly one {name}; found {len(found)}')
    return found[0]


def choose_source(items, explicit=None):
    reports = [i for i in items if i.get('type') == 'Report']
    for name in ((explicit,) if explicit else (SOURCE_CANDIDATES[0],)):
        matches = [i for i in reports if i.get('displayName') == name]
        if len(matches) > 1:
            raise RuntimeError(f'Multiple reports named {name}; cannot choose safely.')
        if matches:
            return matches[0]
    names = ', '.join(sorted(i.get('displayName', '') for i in reports)) or '(none)'
    raise RuntimeError(f'No matching source report. Available reports: {names}. Use --source-report "exact report name" if needed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview-only', action='store_true')
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--source-report', help='Exact name of an existing report connected to SM_Retail_Analytics')
    args = parser.parse_args()
    print(f'Layout checks passed: {validate_layout()} visuals on {len(pages())} pages.')
    folder = Path(__file__).resolve().parent / 'retail_report_v9_generated'
    folder.mkdir(exist_ok=True)
    if args.preview_only:
        for page in pages():
            for path, value in page.parts():
                f = folder / path
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
        print('Local page definitions:', folder)
        return
    ws = exact(listing('workspaces'), WORKSPACE)['id']
    endpoint = f'workspaces/{ws}'
    items = listing(endpoint + '/items')
    if any(i.get('displayName') == TARGET and i.get('type') == 'Report' for i in items) and not args.prepare_only:
        raise RuntimeError(f'{TARGET} already exists. Nothing overwritten; open it in Fabric.')
    src = choose_source(items, args.source_report)
    print('Reading existing report shell:', src['displayName'], flush=True)
    definition = complete(api(endpoint + '/reports/' + src['id'] + '/getDefinition?format=PBIR', 'post'), True)
    base = definition['definition']['parts']
    (folder / 'source_definition.private.json').write_text(json.dumps(definition, ensure_ascii=False), encoding='utf-8')
    body = {
        'displayName': TARGET,
        'description': 'Retail intelligence V9 | business analytics, historical architecture evidence and dynamic platform observability',
        'definition': {'parts': generate(base)}
    }
    payload = folder / 'create_report.private.json'
    payload.write_text(json.dumps(body, ensure_ascii=False), encoding='utf-8')
    print('Prepared:', payload, flush=True)
    if args.prepare_only:
        return
    print('Creating new editable report; previous reports remain intact.', flush=True)
    response = api(endpoint + '/reports', 'post', payload)
    complete(response)
    print('SUCCESS: open workspace and refresh the item list:', TARGET)
    print('Verify all three pages, chart filters, timestamps and page navigation in Reading view.')
    print('Do not publish the .private.json payloads to GitHub.')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, KeyError, OSError, subprocess.SubprocessError, ValueError, AssertionError) as e:
        raise SystemExit('ERROR: ' + str(e))
