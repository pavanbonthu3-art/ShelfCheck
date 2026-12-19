"""Run without third-party packages or touching the user's database."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import server


class InventoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        redirect = patch.object(server,'REPORTS',root)
        redirect.start()
        self.addCleanup(redirect.stop)
        seed = dict(stores={'A':'Test store','B':'Second store'},
                    items=[[s,'SKU1','Tea','Drinks',18,'2026-09-30'] for s in 'AB'])
        (root/'inventory.json').write_text(json.dumps(seed))
        server.initialize()
        self.request = dict(store='A',sku='SKU1',version=0,qty=15,reason='Physical count')

    def save(self,**overrides):
        with server.database(True) as db:
            return server.adjust(db,self.request|overrides,'Test manager')

    def test_save_restart_conflict_undo(self):
        event=self.save()
        server.initialize()
        with self.assertRaises(server.Problem):
            self.save(qty=11)
        with server.database() as db:
            self.assertEqual([r[0] for r in db.execute('SELECT qty FROM stock ORDER BY store')],[15,18])
        self.save(version=event['id'],undo=True)
        with server.database() as db:
            rows=db.execute('SELECT * FROM changes ORDER BY id').fetchall()
            self.assertEqual([(r['before'],r['after']) for r in rows],[(18,15),(15,18)])
            self.assertEqual(rows[1]['reversed_id'],event['id'])
            self.assertTrue(rows[0]['stamp'].endswith('+05:30'))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('DELETE FROM changes')

    def test_guardrails(self):
        for v in [-1,1.5,True,18,0,1000001]:
            with self.assertRaises(server.Problem):
                self.save(qty=v)
        self.assertEqual(self.save(qty=0,confirm=True)['qty'],0)

    def test_rollback(self):
        with server.database() as db:
            db.execute("""CREATE TRIGGER stop BEFORE UPDATE ON stock
                       BEGIN SELECT RAISE(ABORT,'fail'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.save()
        with server.database() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM changes').fetchone()[0],0)


if __name__=='__main__':
    unittest.main()
