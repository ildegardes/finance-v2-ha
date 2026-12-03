"""Run browser journeys with real classification and projection on disposable SQLite."""
import os
import subprocess
import threading
import unittest
from wsgiref.simple_server import make_server

import test_open_finance_adjusted as fixture
from test_open_finance_integrated_ui import Quiet


class CashCardsBrowser(unittest.TestCase):
    def test_cash_cards_classification_and_recovery(self):
        data = fixture.ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
        self.addCleanup(data.doCleanups)
        data.setUp()
        data.test_a_monthly_projection_and_single_account_transfer()
        for index in range(22):
            data.transaction(f'shop-{index:02}','1','EXPENSE',day='2026-11-12',
                             category='Compras sintéticas',subcategory='Mercado sintético')
        data.transaction('pending-nov','50',direction='CREDIT',day='2026-11-12')
        data.transaction('usd-nov','3','EXPENSE',day='2026-11-12',currency='USD')
        data.transaction('quality-nov','unknown',day='2026-11-12')
        data.case.fixture.no_network.stop()
        server = make_server('127.0.0.1',0,data.app,handler_class=Quiet)
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            run = subprocess.run(['node','tests/open_finance_cash_cards_ui.cjs',
                                  f'http://127.0.0.1:{server.server_port}'],
                                 capture_output=True,text=True,encoding='utf8',timeout=150)
            self.assertEqual(run.returncode,0,run.stderr+'\n'+run.stdout)
            self.assertIn('PASS:',run.stdout)
            if os.environ.get('OF_PHASE32_EVIDENCE'):
                print(run.stdout.strip())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(5)
