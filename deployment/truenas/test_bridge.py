"""Hosted lab. Feed real bridge and adapter states to the manager before VM startup."""
import json
import os
import subprocess as sp
from pathlib import Path

import manager as m
from test_setup import Server


def link(name):
    info, = json.loads(sp.check_output(['ip','-j','addr','show','dev',name]))
    return dict(flags=info['flags'],link_state='LINK_STATE_'+info['operstate'],link_address=info['address'],
                aliases=[dict(type='INET',address=a['local'],netmask=a['prefixlen'])
                         for a in info['addr_info'] if a['family']=='inet'])


class Lab(Server):
    def call(self,op,*args,**kw):
        if op=='interface.update':
            assert args==('xeltest0',{'ipv4_dhcp':True})
            return
        if op=='interface.query':
            for row in self.net:
                row['state']=link(row['name'])
        return super().call(op,*args,**kw)


if __name__=='__main__':
    assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and not Path('/etc/truenas').exists()
    api=Lab()
    api.net[0].update(name='xeltest0',aliases=[],ipv4_dhcp=True,ipv6_auto=True)
    api.routers[0]['interface']='xeltest0'
    host,lan,dhcp,existing=m.network(api)
    assert dhcp and not existing and host=='192.168.10.5'
    m.bridge(api,lan)
    state=link(m.BRIDGE)
    print('Empty bridge',state['flags'],state['link_state'])
    assert 'UP' in state['flags'] and 'LOWER_UP' not in state['flags']
    assert 'interface.checkin' in api.events
    m.bridge(api,lan)
    assert api.events.count('interface.commit')==1
    print('PASS: manager accepted actual empty Linux bridge and resumed without another commit')
