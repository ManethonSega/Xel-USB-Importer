"""Use the same fixtures, real binaries, selection and preview checks on registered images."""
import os,tempfile,sys
from pathlib import Path
from unittest.mock import patch
from test_r5_recovery import prepare,register,client,usb
from lab_r6_direct import exercise


def saved(self,method,provider):
    import lab_r5_drive_actions as drive
    with (tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[])):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        img.write_bytes(drive.whole_disk('fixture-a'))
        with client(app) as session:
            key=register(app)
            drive.browser(session,root/'output',method,{'image':key})
            assert img.read_bytes()==drive.whole_disk('fixture-a')


if __name__=='__main__':
    with patch('lab_r5_drive_actions.DriveActions.exercise',saved):
        for fs in (('ntfs','exfat') if len(sys.argv)>2 else ('ext4',) if len(sys.argv)==2 else
                   ('hfs+','hfsx','fat12','fat16','fat32','ext2','ext3')):
            for method in ('C','D+','Combined'):exercise(fs,method,'saved')
