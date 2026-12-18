"""Sankey contract exercised through the same synthetic WSGI as the source projection."""
from decimal import Decimal
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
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

    def test_family_income_is_separate_and_conserved(self):
        add = self.fixture.transaction
        category = 'Contribuição familiar — Exemplo'
        add('pix', '300', 'INCOME', 'CREDIT', category=category)
        add('plain', '20', 'INCOME', 'CREDIT', category='CONTRIBUICAO FAMILIAR')
        add('other', '55', 'INCOME', 'CREDIT', category='Contribuição familiar eventual')
        add('debit', '10', 'EXPENSE', category=category)
        from types import SimpleNamespace
        from finance_v2.open_finance_adjusted_facts import _group
        pending = SimpleNamespace(direction='incoming', nature='INCOME', category=category,
                                  classification={'state':'PENDING'})
        self.assertEqual(_group(pending),'pending_incoming')
        for mode in ('economic','cash'):
            result = self.read(mode)
            self.assertEqual(result['totals'], self.fixture.totals())
            self.assertEqual(result['totals']['effective_income'], '4375')
            self.assertEqual(result['totals']['by_group']['other_income'], '55')
            graph = result['graph']
            self.assertTrue(conserved(graph['nodes'],graph['edges']))
            node = next(n for n in graph['nodes'] if n['id']=='family_contribution')
            self.assertEqual((node['label'],node['amount']),('Contribuição familiar','320'))
            details = self.read('details',**node['selection'],disposition='included')
            self.assertEqual({r['category'] for r in details['details']['items']},{category,'CONTRIBUICAO FAMILIAR'})
            self.assertEqual(details,self.harness.tool('get_financial_sankey',
                {**self.scope,'mode':'details',**node['selection'],'disposition':'included'},token=management.READONLY))

    def test_hierarchy_paginated_detail_and_selection_totals(self):
        hierarchy = self.read('categories')['hierarchy']
        record = next(n for n in hierarchy['nodes'] if n['label'] == 'Habitação')
        response = self.read('details', **record['selection'], disposition='included', page_size=1)
        value = response['details']
        graph = response['hierarchy']
        self.assertTrue(conserved(graph['nodes'], graph['edges']))
        self.assertEqual({item['id'] for item in graph['nodes'] if item['column'] == 1}, {record['id'], 'others'})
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
        self.assertEqual(funding['target'], 'consumption')
        self.assertEqual(next(node for node in graph['nodes'] if node['id']=='funding')['label'], 'Déficit econômico')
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
        current = Application.mcp_tools(None) + [tool.definition() for tool in TOOLS.values()]
        # Check the expanded catalog, then project just the new enum value out
        # of the historical snapshots without mutating the live tool definitions.
        catalog_now = json.dumps({t['name']:t for t in current},sort_keys=True,separators=(',',':'))
        self.assertEqual(sha256(catalog_now.encode()).hexdigest(),
                         'c2aea9423e8ddbb4cd15427fdf0149a8f484339124b25a960c2ccd93b66e44ad')
        prior = catalog_now.replace('"salary","family_contribution","other_income"', '"salary","other_income"')
        current = list(json.loads(prior).values())
        inventory = json.loads((Path(__file__).resolve().parents[1] / 'docs/open-finance/fase-4-10-catalogo.json')
                               .read_text(encoding='utf8'))
        current_by_name = {tool['name']:tool for tool in current}
        additions5 = {'finance_audit_asset_classification','finance_preview_asset_classification_batch',
                      'finance_confirm_asset_classification_batch','finance_get_adjusted_overview',
                      'finance_get_open_finance_overview'}
        self.assertTrue(additions5 <= current_by_name.keys())
        current_by_name = {k:v for k,v in current_by_name.items() if k not in additions5}
        baseline_by_name = {name:tool for name,tool in current_by_name.items() if name not in inventory['new_tools']}
        for label, definitions in (('base',baseline_by_name),('current',current_by_name)):
            encoded = json.dumps(definitions,sort_keys=True,separators=(',',':')).encode()
            self.assertEqual(len(definitions),inventory[label+'_count'])
            self.assertEqual(sha256(encoded).hexdigest(),inventory[label+'_sha256'])
        current = list(baseline_by_name.values())
        before_phase49 = [tool for tool in current if not tool['name'].endswith('_instrument_evidence')]
        catalog = json.dumps(sorted(before_phase49,key=lambda tool:tool['name']),sort_keys=True).encode()
        self.assertEqual(len(before_phase49),107)
        self.assertEqual(sha256(catalog).hexdigest(),'a3e1819e71a9b73d8a5922c8116a732517559629c89dc53fe7ccc5bfb6a258a4')
        additions = {'finance_audit_reconciliation', 'finance_preview_reconciliation_evidence',
                     'finance_confirm_reconciliation_evidence', 'finance_list_instrument_evidence',
                     'finance_preview_instrument_evidence', 'finance_confirm_instrument_evidence'}
        previous = [tool for tool in current if tool['name'] not in additions]
        previous_bytes = json.dumps(sorted(previous, key=lambda tool: tool['name']), sort_keys=True).encode()
        self.assertEqual(len(previous), 104)
        self.assertEqual(sha256(previous_bytes).hexdigest(), '2f0f3335ea76d148f1f3295a3e7bb8b54a7f1d333cd7ce67a4deb2f25af88873')
        before = [tool for tool in previous if tool['name'] != 'finance_get_financial_sankey']
        encoded = json.dumps(sorted(before, key=lambda tool: tool['name']), sort_keys=True).encode()
        self.assertEqual(len(before), 103)
        self.assertEqual(sha256(encoded).hexdigest(), 'c44f2669dee20de0d71cb1ae71c32445686c11ac45ef84d8b07bc0ce3512c7e7')

    def test_negative_consumption_is_a_signed_credit_and_categories_use_table(self):
        bill = self.fixture.bill('synthetic-credit-bill', '120')
        self.fixture.transaction('synthetic-credit', '1400', 'REVERSAL', 'CREDIT', account='account-CREDIT',
                                 bill=bill[-1], category='Habitação')
        economics = self.read('economic')
        self.assertEqual(economics['totals']['net_consumption'], '-250')
        link = next(edge for edge in economics['graph']['edges'] if edge['semantics'] == 'consumption_credit')
        self.assertEqual(link['amount'], '250')
        self.assertEqual(link['signed_amount'], '-250')
        self.assertTrue(conserved(economics['graph']['nodes'], economics['graph']['edges']))
        categories = self.read('categories')['hierarchy']
        self.assertEqual(categories['fallback_reason'], 'CATEGORY_CREDIT_REQUIRES_TABLE')
        self.assertFalse(categories['edges'])
        self.assertTrue(any(row['amount'].startswith('-') for row in categories['nodes']))

    def test_openapi_adds_read_only_endpoint_and_keeps_existing_resource_schema(self):
        paths = Application.openapi(None)['paths']
        operation = paths['/api/v2/open-finance/sankey']['get']
        self.assertIn('409', operation['responses'])
        self.assertIn('/api/v2/open-finance/resources', paths)
        self.assertEqual(set(paths['/api/v2/open-finance/sankey']), {'get'})


    def test_official_audit_monthly_annual_and_custom_matches_sankey(self):
        script = Path(__file__).resolve().parents[1] / 'tools/finance_v17_projection_audit.py'
        spec = spec_from_file_location('sankey_projection_audit', script)
        auditor = module_from_spec(spec)
        spec.loader.exec_module(auditor)

        def rest(query):
            status, payload = self.fixture.call('adjusted', query={
                key: ('1' if value else '0') if type(value) is bool else value for key, value in query.items()
            })
            self.assertEqual(status, 200, payload)
            return payload

        def mcp(query):
            return self.harness.tool('get_adjusted_projection', query, token=management.READONLY)

        for number in range(25):
            self.fixture.transaction(f'pagination-{number}', '1.23', 'EXPENSE', category='Teste de paginação')

        periods = (('2026-10-01', '2026-10-31'), ('2026-01-01', '2026-12-31'), ('2026-10-04', '2026-11-09'))
        for start, end in periods:
            with self.subTest(start=start, end=end):
                scope = {**self.scope, 'start': start, 'end': end}
                evidence = auditor.audit(rest, mcp, scope, page_size=25)
                self.assertTrue(evidence['passed'], evidence)
                data = self.read('economic', start=start, end=end)
                self.assertEqual(data['snapshot'], evidence['snapshot'])
                self.assertEqual(data['count'], evidence['facts'])
                self.assertEqual(data['totals'], rest({**scope, 'view': 'cards'})['currencies']['BRL'])
