"""Render the adjusted dashboard and evidence views against a real synthetic WSGI app."""
import os
import subprocess
import threading
import unittest
from wsgiref.simple_server import make_server

import test_open_finance_adjusted as fixture
from test_open_finance_integrated_ui import Quiet


class BrowserPilots(unittest.TestCase):
    def test_overviews(self):
        data=fixture.ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
        self.addCleanup(data.doCleanups)
        data.setUp()
        data.test_a_monthly_projection_and_single_account_transfer()
        data.case.fixture.no_network.stop()
        server=make_server('127.0.0.1',0,data.app,handler_class=Quiet)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            run=subprocess.run(['node','tests/phase5_ui.cjs',f'http://127.0.0.1:{server.server_port}'],
                               capture_output=True,text=True,encoding='utf8',timeout=90)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('PASS:',run.stdout)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(5)
