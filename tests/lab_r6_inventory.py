"""Summarize actual browser events against the two static app templates."""
import csv
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import sys


class Inventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons=[]

    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='button' and attrs.get('id'):
            self.buttons.append((attrs['id'],self.getpos()[0]))


def report(source,destination):
    counts=Counter()
    records=[]
    for f in sorted(source.glob('*.tsv')):
        with f.open() as stream:
            for row in csv.reader(stream,delimiter='\t',quoting=csv.QUOTE_NONE):
                test,mode,path,fragment,width,event,kind,key,parent,label,n=row
                assert mode in ('C','D+','Combined')
                if kind=='button' and event=='click' and key:
                    counts['index' if path.startswith('/archive') else 'usb',key,mode]+=int(n)
                records.append(row)
    destination.mkdir(parents=True,exist_ok=True)
    with (destination/'actions.tsv').open('w') as stream:
        print('suite','mode','path','fragment','width','event','tag','id','container','label','count',sep='\t',file=stream)
        for row in records:
            print(*row,sep='\t',file=stream)
    with (destination/'buttons.tsv').open('w') as stream:
        print('template','line','button','C','D+','Combined',sep='\t',file=stream)
        for template in ('usb','index'):
            dom=Inventory()
            dom.feed(Path('xel_importer/static',template+'.html').read_text())
            for key,number in dom.buttons:
                print(template,number,key,*(counts[template,key,m] for m in ['C','D+','Combined']),sep='\t',file=stream)


if __name__=='__main__':
    report(Path(sys.argv[1]),Path(sys.argv[2]))
