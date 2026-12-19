import unittest
import test_inventory
import server
import scans


class TestEvents(unittest.TestCase):
    setUp=test_inventory.InventoryTest.setUp

    def submit(self,kind,ref,lines):
        with server.database(True) as db:
            return scans.process(db,dict(store='A',kind=kind,ref=ref,lines=lines),'Cashier',server.check)

    def test_receipts(self):
        code=scans.demo_code('SKU1')
        self.assertEqual(self.submit('sale','r1',{code:1})['items'][0]['after'],17)
        self.assertTrue(self.submit('sale','r1',{code:1})['duplicate'])
        with self.assertRaises(server.Problem):
            self.submit('sale','r1',{code:3})
        self.assertEqual(self.submit('sighting','d1',{code:4})['items'][0]['after'],17)
        self.assertEqual(self.submit('delivery','d2',{code:5})['items'][0]['after'],22)
        for val in [0,1.5,-1,True,23]:
            with self.assertRaises(server.Problem):
                self.submit('sale','r2',{code:val})
        with server.database() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM changes').fetchone()[0],2)
            self.assertEqual(db.execute("SELECT qty FROM stock WHERE store='A'").fetchone()[0],22)

    def test_alias_and_atomicity(self):
        with server.database(True) as db:
            scans.process(db,dict(store='A',kind='link',sku='SKU1',code='1234'),'Admin',server.check)
            db.execute("INSERT INTO stock VALUES('A','SKU2','Milk','Drinks',0,'2026-09-30',0)")
            scans.setup(db)
        with self.assertRaises(server.Problem):
            self.submit('sale','blocked',{'1234':2,scans.demo_code('SKU2'):1})
        self.assertEqual(self.submit('sale','r3',{'1234':2})['items'][0]['after'],16)


if __name__=='__main__':
    unittest.main()
