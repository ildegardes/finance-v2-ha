"""Sankey contract exercised through the same synthetic WSGI as the source projection."""
from decimal import Decimal
from hashlib import sha256
import json
import unittest

from finance_v2.api import Application
from finance_v2.finance_sankey_graph import conserved
from finance_v2.mcp_management import TOOLS
import test_mcp_management as management


class SankeyTests(unittest.TestCase):
    def setUp(self):
        self.harness = management.ManagementTests()
        self.addCleanup(self.harness.doCleanups)
        self.harness.setUp()
        self.fixture = self.harness.fixture
        self.fixture.transaction('income-a', '4000', 'SALARY', 'CREDIT')
        self.fixture.transaction('expense-a', '1000', 'EXPENSE', category='Habitação')
        self.fixture.transaction('expense-b', '150', 'EXPENSE', category='Transporte')
        self.fixture.transaction('investment', '500', 'APPLICATION')
        self.fixture.transaction('income-usd', '100', 'SALARY', 'CREDIT', currency='USD')
        self.scope = {'start': '2026-10-01', 'end': '2026-10-31', 'currency': 'BRL'}

    def read(self, mode, **options):
        request = {**self.scope, 'mode': mode, **options}
        status, data = self.fixture.call('sankey', query=request)
        self.assertEqual(status, 200, data)
        self.assertEqual(data['contract'], 'FINANCE-SANKEY/1')
        data.pop("request_id", None)
        return data

    def test_economic_cash_and_adjusted_projection_match(self):
        for mode in ('economic', 'cash'):
            data = self.read(mode)
            self.assertEqual(data['totals'], self.fixture.totals())
            self.assertEqual(data['totals']['effective_income'], '4000')
            self.assertTrue(conserved(data['graph']['nodes'], data['graph']['edges']))
            self.assertIsNone(data['graph']['fallback_reason'])
        self.assertEqual(self.read('economic', currency='USD')['totals']['effective_income'], '100')

    def test_hierarchy_paginated_detail_and_selection_totals(self):
        hierarchy = self.read('categories')['hierarchy']
        record = next(n for n in hierarchy['nodes'] if n['label'] == 'Habitação')
        value = self.read('details', **record['selection'], disposition='included', page_size=1)['details']
        self.assertEqual(Decimal(value['selection_total']), Decimal(record['amount']))
        self.assertEqual(value['total'], 1)
        self.assertEqual(value['items'][0]['reconciliation'], 'UNLINKED')
        pages = [self.read('details', page=index, page_size=1)['details']['items'] for index in range(1, 5)]
        self.assertEqual(len({row[0]['id'] for row in pages}), 4)

    def test_deficit_and_data_gaps_remain_visible(self):
        self.fixture.transaction('large', '4800', 'EXPENSE')
        graph = self.read('economic')['graph']
        funding = next(row for row in graph['edges'] if row['semantics'] == 'funding_required')
        self.assertEqual(Decimal(funding['amount']), 1950)
        self.assertEqual(Decimal(funding['signed_amount']), -1950)
        self.assertTrue(conserved(graph['nodes'], graph['edges']))
        quality = self.read('quality')
        self.assertFalse(quality['coverage']['period_completeness_established'])
        self.assertIn('invariants', quality['quality'])

    def test_comparison_zero_base_and_snapshot_conflict(self):
        result = self.read('comparison', a_start='2026-09-01', a_end='2026-09-30')
        self.assertEqual(result['comparison']['first']['period']['end'], '2026-09-30')
        self.assertEqual(result['comparison']['deltas']['saving_rate']['percentage_points'], None)
        self.assertIsNone(result['comparison']['deltas']['effective_income']['relative'])
        self.assertEqual(len(result['comparison']['increases']), 2)
        self.fixture.transaction('new-expense', '20', 'EXPENSE')
        status, _ = self.fixture.call('sankey', query={**self.scope, 'mode': 'details',
                                                      'expected_snapshot': result['snapshot']})
        self.assertEqual(status, 409)

    def test_every_view_matches_authorized_mcp_and_existing_catalog(self):
        for mode in ('economic', 'cash', 'categories', 'details', 'comparison', 'quality'):
            arguments = {'a_start': '2026-09-01', 'a_end': '2026-09-30'} if mode == 'comparison' else {}
            self.assertEqual(self.read(mode, **arguments), self.harness.tool(
                'get_financial_sankey', {**self.scope, 'mode': mode, **arguments}, token=management.READONLY))
        self.assertEqual(self.harness.tool('get_financial_sankey', self.scope, token=management.LEGACY, status=403), 'FORBIDDEN')
        before = Application.mcp_tools(None) + [
            tool.definition() for name, tool in TOOLS.items() if name != 'finance_get_financial_sankey']
        encoded = json.dumps(sorted(before, key=lambda tool: tool['name']), sort_keys=True).encode()
        self.assertEqual(len(before), 103)
        self.assertEqual(sha256(encoded).hexdigest(), 'c44f2669dee20de0d71cb1ae71c32445686c11ac45ef84d8b07bc0ce3512c7e7')
