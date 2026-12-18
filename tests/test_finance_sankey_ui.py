"""Run six Sankey views end to end on disposable synthetic SQLite."""
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import threading
import unittest
from wsgiref.simple_server import make_server

from finance_v2.domain.clock import FixedClock
import test_open_finance_adjusted as fixture
from test_open_finance_integrated_ui import BrowserFixtureServer, Quiet

ROOT = Path(__file__).resolve().parents[1]


class SankeyBrowserTests(unittest.TestCase):
    def test_six_views_and_responsive_evidence(self):
        base = fixture.ProjectionTests()
        self.addCleanup(base.doCleanups)
        base.setUp()
        clock = FixedClock(datetime(2026, 12, 6, 12, tzinfo=timezone.utc), 'UTC')
        base.app.clock = clock
        for month, scale in (('10', 1), ('11', 2)):
            def add(key, amount, nature, direction='DEBIT', **extra):
                return base.transaction(month+'-'+key, str(amount), nature, direction, day=f'2026-{month}-06', **extra)
            add('salary', 6500 + 180*scale, 'SALARY', 'CREDIT')
            add('family', 200, 'INCOME', 'CREDIT', category='Contribuição familiar — Exemplo')
            add('projects', 800 + 100*scale, 'INCOME', 'CREDIT')
            add('dividends', 320 + 40*scale, 'INVESTMENT_INCOME', 'CREDIT', asset='ABCD3')
            add('investment', 1600, 'APPLICATION')
            add('sale', 100, 'REDEMPTION', 'CREDIT')
            add('adjustment', 160, 'BORROWING', 'CREDIT')
            add('reversal', 130, 'ADJUSTMENT')
            add('pending', 107, None)
            add('pending-income', 72, None, 'CREDIT')
            for key, label, amount in (
                ('home', 'Habitação', 1450), ('food', 'Alimentação', 635), ('transit', 'Mobilidade', 430),
                ('learning', 'Educação', 365), ('wellbeing', 'Saúde', 290), ('internet', 'Comunicação', 160),
                ('local', 'Lazer', 135), ('equipment', 'Equipamentos', 110), ('services', 'Serviços locais', 90),
            ):
                add(key, amount+scale*20, 'EXPENSE', category=label)
            add('market', 120, 'EXPENSE', category='Alimentação', subcategory='Mercado')
            add('bakery', 55, 'EXPENSE', category='Alimentação', subcategory='Padaria')
            add('lunch', 84, 'EXPENSE', category='Alimentação', subcategory='Restaurante')
        base.resource('transactions','account-BANK','posted-later', {
            'id':'posted-later','accountId':'account-BANK','description':'Compra sintética a efetivar',
            'amount':'25','date':'2026-11-18','type':'DEBIT','currencyCode':'BRL','status':'PENDING'})
        with make_server('127.0.0.1', 0, base.app, server_class=BrowserFixtureServer, handler_class=Quiet) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                process = subprocess.run(
                    ['node', str(ROOT/'tests/finance_sankey_ui.cjs'), f'http://127.0.0.1:{server.server_port}',
                     base.case.settings.ui_token],
                    cwd=ROOT, capture_output=True, text=True, encoding='utf8', timeout=150,
                )
                self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            finally:
                server.shutdown()
                thread.join()


if __name__=='__main__':
    unittest.main()
