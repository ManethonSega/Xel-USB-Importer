"""Pure parsing/ownership checks for the hosted quota-lab cleanup gate."""
import importlib.util
from pathlib import Path

import unittest
from unittest.mock import patch
import tempfile

spec = importlib.util.spec_from_file_location('quota_lab', Path(__file__).parent / 'virtual_lab' / 'quota.py')
quota = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quota)


def topology(pool='xelci_fixture', leaf='101', extra=''):
    return f'''  pool: {pool}
 state: ONLINE
config:

        NAME         STATE     READ WRITE CKSUM
        {pool} ONLINE       0     0     0
          {leaf} ONLINE       0     0     0
{extra}
errors: No known data errors'''


class QuotaHarnessTests(unittest.TestCase):
    def test_exact_single_vdev_topology(self):
        assert quota.pool_leaf(topology(), 'xelci_fixture') == '101'
        for status in (topology(pool='other'), topology(leaf='device'),
                       topology(extra='          202 ONLINE 0 0 0'),
                       topology().replace('101 ONLINE', '101 OFFLINE'), 'missing'):
            with self.assertRaises(ValueError):
                quota.pool_leaf(status, 'xelci_fixture')


    def test_pool_identity_cross_checks_exact_generated_file(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        tmp_path = Path(temp.name)
        # No native ZFS operation: these are ownership-parser regressions only.
        image = tmp_path / 'fixture.file'
        image.write_bytes(b'generated fixture')
        pool, guid, leaf = 'xelci_fixture', '123', '101'
        st = image.stat()
        ident = st.st_dev, st.st_ino
        labels = lambda path: f"name: '{pool}'\npool_guid: {guid}\nguid: {leaf}\npath: '{path}'"
        responses = {('zpool', 'get', '-Hp', '-o', 'value', 'guid', pool): guid,
                     ('zpool', 'status', '-g', pool): topology(),
                     ('zdb', '-l', image): labels(image)}
        mock = patch.object(quota, 'output', lambda *args: responses[args]); mock.start(); self.addCleanup(mock.stop)
        quota.verify_pool(image, pool, guid, leaf, ident)
        responses[('zdb', '-l', image)] = labels(image.with_name('another.file'))
        with self.assertRaisesRegex(ValueError, 'label ownership'):
            quota.verify_pool(image, pool, guid, leaf, ident)
        responses[('zdb', '-l', image)] = labels(image)
        responses[('zpool', 'get', '-Hp', '-o', 'value', 'guid', pool)] = '999'
        with self.assertRaisesRegex(ValueError, 'Pool GUID'):
            quota.verify_pool(image, pool, guid, leaf, ident)
        responses[('zpool', 'get', '-Hp', '-o', 'value', 'guid', pool)] = guid
        image.rename(image.with_suffix('.old'))
        image.write_bytes(b'replacement')
        with self.assertRaisesRegex(ValueError, 'Backing identity'):
            quota.verify_pool(image, pool, guid, leaf, ident)
