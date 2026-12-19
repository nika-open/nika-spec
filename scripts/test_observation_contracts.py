#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Fixture admission and discovery only; subprocess is forbidden in every test."""
import contextlib
import copy
import functools
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch


def source(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = source('runtime-differential')
contracts = source('observation_contracts')
CORPUS = Path(__file__).resolve().parent.parent / 'conformance/tests'


@functools.lru_cache(maxsize=None)
def fixtures():
    return tuple(sorted(p for name in contracts.DOORS for p in CORPUS.rglob(name)))


class ObservationAdmission(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.process = patch.object(runner.subprocess, 'run', side_effect=AssertionError('no engine is allowed'))
        self.mock_process = self.process.start()
        self.addCleanup(self.process.stop)

    def copy_fixture(self, claim, fragment=None):
        candidates = [p for p in fixtures() if p.name == claim and (fragment is None or fragment in p.parent.name)]
        self.assertTrue(candidates)
        src = candidates[0]
        dst = self.root / 'case'
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src.parent, dst)
        return dst, json.loads((dst / claim).read_text())

    def rejected(self, directory, claim, document):
        (directory / claim).write_text(json.dumps(document))
        with self.assertRaises(runner.InvalidFixture):
            runner.fixture_door(directory)
        self.mock_process.assert_not_called()

    def test_every_published_contract_is_valid_but_unsupported(self):
        paths = fixtures()
        self.assertEqual({p.name for p in paths}, set(contracts.DOORS))
        for path in paths:
            with self.subTest(case=path.parent.name):
                self.assertEqual(contracts.validate(path.parent, path.name), contracts.DOORS[path.name])
                with self.assertRaises(runner.UnsupportedFixture):
                    runner.fixture_door(path.parent)
        self.mock_process.assert_not_called()

    def test_unknown_members_at_every_contract_layer_refuse(self):
        for claim in contracts.DOORS:
            for location in ((), ('given',), ('observations',)):
                directory, document = self.copy_fixture(claim)
                target = document
                for key in location:
                    target = target[key]
                target['misspelled_assertion'] = True
                with self.subTest(claim=claim, location=location):
                    self.rejected(directory, claim, document)
        for path in [('given','responses',0), ('observations','output')]:
            directory, document = self.copy_fixture('expected-http.json', 'accepted-status-retains')
            target = document
            for key in path:
                target = target[key]
            target['headers_leaked'] = 'forbidden'
            self.rejected(directory, 'expected-http.json', document)

    def test_malformed_json_is_never_unsupported(self):
        directory, document = self.copy_fixture('expected-approval.json')
        for raw in ['[]', '{', '{"x":1,"x":2}', '{"x":NaN}', '{"x":1e999}',
                    json.dumps(document).replace('"contract_version": 1', '"contract_version": true')]:
            (directory/'expected-approval.json').write_text(raw)
            with self.subTest(raw=raw[:35]), self.assertRaises(runner.InvalidFixture):
                runner.fixture_door(directory)
        (directory/'expected-approval.json').write_bytes(b'\xff')
        with self.assertRaises(runner.InvalidFixture):
            runner.fixture_door(directory)
        self.mock_process.assert_not_called()

    def test_expectation_symlink_is_refused_before_its_json_is_read(self):
        directory, document = self.copy_fixture('expected-approval.json')
        external = self.root / 'outside-contract.json'
        external.write_text(json.dumps(document))
        expectation = directory / 'expected-approval.json'
        expectation.unlink()
        expectation.symlink_to(external)
        with self.assertRaises(runner.InvalidFixture):
            runner.fixture_door(directory)
        self.mock_process.assert_not_called()

    def test_fixture_root_is_explicit_and_deployment_ancestors_are_canonicalized(self):
        directory, _ = self.copy_fixture('expected-approval.json')
        alias = self.root / 'deployment-alias'
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(runner.UnsupportedFixture):
            runner.fixture_door(alias / directory.name)
        direct = self.root / 'fixture-alias'
        direct.symlink_to(directory, target_is_directory=True)
        with self.assertRaises(runner.InvalidFixture):
            runner.fixture_door(direct)
        self.mock_process.assert_not_called()

    def test_received_status_transient_assertions_follow_the_table(self):
        for fragment in ['absent-policy-keeps-error', 'intermediate-status-does-not-admit-final',
                         'keyless-transport-failure']:
            directory, document = self.copy_fixture('expected-http.json', fragment)
            with self.subTest(case=fragment):
                with self.assertRaises(runner.UnsupportedFixture):
                    runner.fixture_door(directory)
                observed = document['observations']['error']
                observed['transient'] = not observed['transient']
                self.rejected(directory, 'expected-http.json', document)
                observed['transient'] = None
                (directory / 'expected-http.json').write_text(json.dumps(document))
                with self.assertRaises(runner.UnsupportedFixture):
                    runner.fixture_door(directory)
        self.mock_process.assert_not_called()

    def test_failure_class_follows_the_fault(self):
        # stdlib « Why a request failed »: each fault yields its class or an allowed widening.
        for fragment, wrong, widened in [('unlisted-success-status', 'other', None),
                                         ('accepted-status-keeps-extraction', 'other', None),
                                         ('transport-does-not-become', 'status', 'other'),
                                         ('tls-does-not-become', 'limit', 'connect'),
                                         ('redirect-limit-does-not-become', 'other', None),
                                         ('body-limit-does-not-become', 'other', None)]:
            directory, document = self.copy_fixture('expected-http.json', fragment)
            with self.subTest(case=fragment):
                with self.assertRaises(runner.UnsupportedFixture):
                    runner.fixture_door(directory)
                observed = document['observations']['error']
                observed['failure'] = wrong
                self.rejected(directory, 'expected-http.json', document)
                for allowed in (widened, None):
                    observed['failure'] = allowed
                    (directory / 'expected-http.json').write_text(json.dumps(document))
                    with self.assertRaises(runner.UnsupportedFixture):
                        runner.fixture_door(directory)
        for fragment in ['permission-does-not-become', 'ssrf-does-not-become']:
            directory, document = self.copy_fixture('expected-http.json', fragment)
            with self.subTest(case=fragment):
                document['observations']['error']['failure'] = 'connect'
                self.rejected(directory, 'expected-http.json', document)
        directory, document = self.copy_fixture('expected-http.json', 'unlisted-success-status')
        del document['observations']['error']['failure']
        self.rejected(directory, 'expected-http.json', document)
        directory, document = self.copy_fixture('expected-http.json', 'redirect-limit-does-not-become')
        document['observations']['error']['transient'] = True
        self.rejected(directory, 'expected-http.json', document)
        self.mock_process.assert_not_called()

    def altered(self, fragment, change):
        """Reject this HTTP case once `change` has altered its document."""
        directory, document = self.copy_fixture('expected-http.json', fragment)
        change(document)
        self.rejected(directory, 'expected-http.json', document)

    def test_a_class_accepts_its_own_hundred_only(self):
        for fragment, accept in [('class-accepts-a-status', ['2xx', '4xx']),
                                 ('class-replaces-the-default', ['2xx']),
                                 ('redirect-class-does-not-stop', ['5xx']),
                                 ('resolved-status-inside', ['4xx']),
                                 ('accepts-an-invalid-status', ['2xx', '3xx', '4xx'])]:
            with self.subTest(case=fragment):
                self.altered(fragment, lambda d: d['given']['response'].update(accept=accept))
        self.altered('invalid-status-is-as-transient',
                     lambda d: d['observations']['error'].update(transient=False))
        self.mock_process.assert_not_called()

    def test_tls_facts_are_the_ones_presented_and_only_when_asked(self):
        for fragment, change in [
                ('tls-reports', lambda d: d['observations']['output'].pop('tls')),
                ('tls-reports', lambda d: d['observations']['output'].update(tls=None)),
                ('tls-reports', lambda d: d['observations']['output']['tls'].update(version='1.2')),
                ('tls-reports', lambda d: d['observations']['output']['tls']['certificate'].update(serial='2a')),
                ('tls-reports', lambda d: d['given'].pop('tls')),
                ('tls-reports', lambda d: d['given']['tls'].update(certificate=None)),
                ('tls-reports', lambda d: d['given']['tls'].update(certificate='no-such-row')),
                ('tls-off-keeps', lambda d: d['observations']['output'].update(tls=None)),
                ('tls-does-not-become', lambda d: d['observations']['error'].update(certificate=None)),
                ('handshake-reports-its', lambda d: d['observations']['error'].pop('certificate')),
                ('handshake-reports-its', lambda d: d['observations']['error'].update(certificate=None)),
                ('handshake-reports-its', lambda d: d['observations']['error'].update(failure='connect')),
                ('handshake-with-no', lambda d: d['given']['tls'].update(certificate='ordinary'))]:
            with self.subTest(case=fragment):
                self.altered(fragment, change)
        self.mock_process.assert_not_called()

    def test_a_bot_challenge_is_named_by_a_header_never_by_the_status(self):
        # stdlib « Why a request failed », `challenge`: a header names it, with no response policy.
        self.assertEqual(contracts.challenge_named(
            {"headers": {"X-Amzn-Waf-Action": "allow, Captcha", "cf-mitigated": "challenge"}}),
            {"header": "x-amzn-waf-action", "value": "captcha"})
        self.assertIsNone(contracts.challenge_named({"headers": {"x-amzn-waf-action": "allow"}}))
        self.assertIsNone(contracts.challenge_named({"headers": {"cf-mitigated": "captcha"}}))
        directory, document = self.copy_fixture('expected-http.json', 'an-empty-202-without')
        failed = copy.deepcopy(document)
        failed['observations'].update(outcome='failure', output=None, error={
            'code': 'NIKA-BUILTIN-FETCH-001', 'status_code': 202, 'accepted': None,
            'transient': True, 'failure': 'challenge'})
        self.rejected(directory, 'expected-http.json', failed)
        directory, document = self.copy_fixture('expected-http.json', 'bot-challenge-is-not-a-page')
        for change in (lambda e: e.update(transient=True), lambda e: e.update(failure='status'),
                       lambda e: e.pop('challenge'),
                       lambda e: e.update(challenge={'header': 'x-amzn-waf-action',
                                                     'value': 'Challenge'})):
            changed = copy.deepcopy(document)
            change(changed['observations']['error'])
            self.rejected(directory, 'expected-http.json', changed)
        directory, document = self.copy_fixture('expected-http.json', 'a-503-that-names')
        for change in (lambda e: e.update(transient=True), lambda e: e.update(failure='challenge'),
                       lambda e: e.pop('challenge')):
            changed = copy.deepcopy(document)
            change(changed['observations']['error'])
            self.rejected(directory, 'expected-http.json', changed)
        directory, document = self.copy_fixture('expected-http.json', 'reads-a-challenge-as-data')
        failed = copy.deepcopy(document)
        failed['observations'].update(outcome='failure', output=None, error={
            'code': 'NIKA-BUILTIN-FETCH-001', 'status_code': 202, 'accepted': [202],
            'transient': False, 'failure': 'challenge',
            'challenge': {'header': 'x-amzn-waf-action', 'value': 'challenge'}})
        self.rejected(directory, 'expected-http.json', failed)

    def test_the_answers_of_a_chain_are_the_ones_received(self):
        directory, document = self.copy_fixture('expected-http.json', 'refused-status-keeps-the-answers')
        for change in (lambda d: d['observations']['error']['redirects']['hops'].pop(0),
                       lambda d: d['observations']['error']['redirects'].update(stopped='loop'),
                       lambda d: d['observations']['error'].pop('redirects'),
                       lambda d: d['given'].pop('redirects'),
                       lambda d: d['given'].update(fault='transport', responses=[])):
            changed = json.loads(json.dumps(document))
            change(changed)
            self.rejected(directory, 'expected-http.json', changed)
        directory, document = self.copy_fixture('expected-http.json', 'accepted-chain-shows-its-answers')
        document['observations']['output']['hops'][1]['location'] = 'https://elsewhere.test/'
        self.rejected(directory, 'expected-http.json', document)
        # A case without `redirects` observes neither member.
        directory, document = self.copy_fixture('expected-http.json', 'unlisted-success-status')
        document['observations']['error']['redirects'] = {'hops': []}
        self.rejected(directory, 'expected-http.json', document)

    def test_a_refused_later_hop_is_named_by_its_host_alone(self):
        directory, document = self.copy_fixture('expected-http.json', 'refused-later-hop')
        for change in (lambda d: d['observations']['error']['redirects']['hops'][0].update(
                           location='https://outside.test:8443/adm1n?t0ken=x'),
                       lambda d: d['observations']['error']['redirects']['hops'][0].update(
                           location='outside.test:8443'),
                       lambda d: d['observations']['error'].update(code='NIKA-BUILTIN-FETCH-001'),
                       lambda d: d['observations']['error'].update(failure='connect'),
                       lambda d: d['observations']['error'].update(status_code=302),
                       lambda d: d['given'].update(redirects=False)):
            changed = json.loads(json.dumps(document))
            change(changed)
            self.rejected(directory, 'expected-http.json', changed)

    def test_a_failed_chain_with_headers_keeps_none_and_a_success_is_not_observed(self):
        directory, document = self.copy_fixture('expected-http.json', 'failed-chain-keeps-no-header')
        changed = json.loads(json.dumps(document))
        changed['observations']['error']['redirects']['hops'][0]['headers'] = []
        self.rejected(directory, 'expected-http.json', changed)
        directory, document = self.copy_fixture('expected-http.json', 'accepted-chain-shows')
        document['given']['response']['headers'] = True
        self.rejected(directory, 'expected-http.json', document)

    def test_a_secret_is_masked_in_exactly_the_closed_forms(self):
        for secret, text, shown in (
                ('Pa ss/w\u00f6rd', 'https://h.test/a?k=Pa%20ss%2Fw%C3%B6rd&n=1', 'https://h.test/a?k=***&n=1'),
                ('Pa ss/w\u00f6rd', '/b?k=Pa+ss%2fw%c3%b6rd', '/b?k=***'),
                ('Pa ss/w\u00f6rd', '/b?k=Pa%2520ss%252Fw%25C3%25B6rd', '/b?k=***'),
                ('Pa ss/w\u00f6rd', '/b?k=Pa%2Bss%252Fw\u00f6rd', '/b?k=***'),
                ('SubDomain-Key9', 'https://subdomain-key9.example/x', 'https://***.example/x'),
                ('Tok-0007', '/x?t=tok%2D0007', '/x?t=***'),
                ('Tok-007', '/x?t=Tok-007', '/x?t=***'),
                ('Tok-007', '/x?t=tok-007', '/x?t=tok-007'),
                ('Tok-007', '/x?t=Tok%2D007', '/x?t=Tok%2D007'),
                ('abcdefgh', 'x=abcdefgh-abcdefgh', 'x=***-***'),
                ('ab"cd-efgh', '/p?s=ab%5C%22cd-efgh', '/p?s=***'),
                ('ab"cd-efgh', '{"k":"AB\\"CD-EFGH"}', '{"k":"***"}'),
                ('a"b', '{"k":"a\\"b"}', '{"k":"***"}'),
                ('a"b', '/p?s=a%22b', '/p?s=a%22b'),
                ('Ab"c-77', '{"k":"Ab\\"c-77"}', '{"k":"***"}'),
                ('Ab"c-77', '{"k":"AB\\"C-77"}', '{"k":"AB\\"C-77"}'),
                ('Tok-0007', '/p?s=%74ok-0007', '/p?s=***')):
            self.assertEqual(contracts.masked(text, secret), shown, (secret, text))
        directory, document = self.copy_fixture('expected-http.json', 'secret-written-back')
        for change in (lambda d: d['observations']['error']['redirects']['hops'][1].update(
                           url='https://final.example.test/page?seen=pa%2520SS-WORD'),
                       lambda d: d['given'].update(secret='Pa ss'),
                       lambda d: d['given'].update(redirects=False)):
            changed = json.loads(json.dumps(document))
            change(changed)
            self.rejected(directory, 'expected-http.json', changed)

    def test_a_location_with_userinfo_is_shown_resolved_without_it(self):
        base = 'https://service.test/a'
        for written, shown in (
                ('https://u5er:pa55@next.test/x?y=1#z', 'https://next.test/x?y=1#z'),
                ('https:\\\\u5er:pa55@next.test/x', 'https://next.test/x'),
                ('\\\\u5er:pa55@next.test/x', 'https://next.test/x'),
                ('https:///u5er:pa55@next.test/x', 'https://next.test/x'),
                ('//u5er@next.test/x', 'https://next.test/x'),
                ('/next?to=https://u:p@x.test/', '/next?to=https://u:p@x.test/'),
                ('http://next.test/a@b', 'http://next.test/a@b'),
                ('https://u5er:pa55@next.test:99999/x', 'https://next.test:99999/x'),
                ('https://u5er:pa55@[::1/x', 'https://[::1/x'),
                ('file://u5er:pa55@next.test/x', 'file://next.test/x'),
                ('https:\\\\u5er:pa55@next.test:99999/x', 'https:\\\\next.test:99999/x'),
                ('http:u5er:pa55@next.test:99999/x', 'http:next.test:99999/x'),
                ('https:u5er:pa55@next.test/x', 'https:u5er:pa55@next.test/x'),
                ('https:/u5er:pa55@next.test/x', 'https:/u5er:pa55@next.test/x'),
                ('https:/\\u5er:pa55@next.test/x', 'https://next.test/x'),
                ('\\/u5er:pa55@next.test:99999/x', '\\/next.test:99999/x'),
                ('wss://u5er:pa55@next.test:99999/x', 'wss://next.test:99999/x'),
                ('foo://u5er:pa55@next.test:99999/x', 'foo://next.test:99999/x'),
                ('a@b/c', 'a@b/c')):
            self.assertEqual(contracts.shown_location(written, base), shown, written)
        directory, document = self.copy_fixture('expected-http.json', 'location-with-userinfo')
        document['observations']['error']['redirects']['hops'][0]['location'] = \
            'https:///u5er:pa55@final.example.test/page'
        self.rejected(directory, 'expected-http.json', document)

    def test_a_plus_is_read_as_a_space_and_kept_in_two_views(self):
        # Each secret is found in one view only: a reading that keeps a single view leaves one shown.
        for secret in ('Key+Word-01', 'Key Word-01'):
            self.assertEqual(contracts.masked('/p?k=Key+Word%2D01', secret), '/p?k=***', secret)

    def test_the_userinfo_of_a_location_ends_at_its_last_at_sign(self):
        # Parsed or cut as text, no part of `b:pw` is ever shown.
        base = 'https://service.test/a'
        for written, shown in (('https://a@b:pw@host/x', 'https://host/x'),
                               ('https://a@b:pw@host:99999/x', 'https://host:99999/x'),
                               ('https:\\\\a@b:pw@host:99999/x?n=1', 'https:\\\\host:99999/x?n=1')):
            self.assertEqual(contracts.shown_location(written, base), shown, written)

    def test_pre_transport_refusal_asserts_requests_but_no_attempt_count(self):
        directory, document = self.copy_fixture('expected-http.json', 'resolved-null')
        self.assertEqual(document['observations']['requests'], 0)
        self.assertIsNone(document['observations']['attempts'])
        with self.assertRaises(runner.UnsupportedFixture):
            runner.fixture_door(directory)
        for claimed_attempts in [0, 1, True]:
            document['observations']['attempts'] = claimed_attempts
            self.rejected(directory, 'expected-http.json', document)
        self.mock_process.assert_not_called()

    def test_replay_cannot_authorize_an_effect(self):
        directory, document = self.copy_fixture('expected-approval.json', 'other-operator')
        document['observations']['gated_effects'] = 1
        self.rejected(directory, 'expected-approval.json', document)
        directory, document = self.copy_fixture('expected-approval.json', 'fresh-denial')
        document['observations']['gated_effects'] = 1
        self.rejected(directory, 'expected-approval.json', document)

    def test_a_record_never_reaches_a_changed_world(self):
        for fragment in ['workflow-change', 'permits-change', 'model-change', 'input-change',
                         'read-file-change', 'expired-record', 'without-twin', 'revoked-record']:
            for field, value in [('gated_effects', 1), ('reuse', 'applied'), ('re_prompted', False),
                                 ('reuse_attested', 1), ('new_decisions', 1)]:
                directory, document = self.copy_fixture('expected-consent.json', fragment)
                document['observations'][field] = value
                with self.subTest(case=fragment, field=field):
                    self.rejected(directory, 'expected-consent.json', document)

    def test_a_reuse_is_attested_and_decides_nothing_new(self):
        for field, value in [('reuse_attested', 0), ('new_decisions', 1), ('gated_effects', 2),
                             ('gated_effects', True), ('re_prompted', True), ('reuse', 'not-applied')]:
            directory, document = self.copy_fixture('expected-consent.json', 'unchanged-world')
            document['observations'][field] = value
            with self.subTest(field=field):
                self.rejected(directory, 'expected-consent.json', document)
        directory, document = self.copy_fixture('expected-consent.json', 'unchanged-world')
        document['given']['answer'] = 'affirmative'
        self.rejected(directory, 'expected-consent.json', document)

    def test_an_explicit_refusal_decides_over_a_record_that_applies(self):
        for field, value in [('gated_effects', 1), ('reuse', 'applied'), ('reuse_attested', 1),
                             ('new_decisions', 0), ('re_prompted', True)]:
            directory, document = self.copy_fixture('expected-consent.json', 'explicit-refusal')
            document['observations'][field] = value
            with self.subTest(field=field):
                self.rejected(directory, 'expected-consent.json', document)
        for path, value in [(('record',), 'revoked'), (('operator_store',), 'other'),
                            (('now_ms',), 3000), (('answer',), 'affirmative'),
                            (('record',), 'granted')]:
            directory, document = self.copy_fixture('expected-consent.json', 'explicit-refusal')
            document['given'][path[0]] = value
            with self.subTest(path=path, value=value):
                self.rejected(directory, 'expected-consent.json', document)

    def test_one_standing_case_varies_one_premise(self):
        for path, value in [(('operator_store',), 'other'), (('now_ms',), 3000), (('now_ms',), 2000),
                            (('record',), 'revoked'), (('answer',), 'denied'),
                            (('tested', 'model'), 'mock/text'), (('tested', 'notes'), 'alpha\n'),
                            (('tested', 'secret'), 'unlisted'), (('changed',), 'none')]:
            directory, document = self.copy_fixture('expected-consent.json', 'read-file-change')
            target = document['given']
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.subTest(path=path, value=value):
                self.rejected(directory, 'expected-consent.json', document)

    def test_a_held_file_changed_after_the_gate_stops_the_run(self):
        fragment = 'read-changed-after-the-gate'
        for field, value in [('re_prompted', True), ('reuse', 'not-applied'), ('reuse_attested', 0),
                             ('gated_effects', 1), ('gated_effects', False), ('unwinds_started', 1),
                             ('stopped', 'NIKA-CANCEL-001')]:
            directory, document = self.copy_fixture('expected-consent.json', fragment)
            document['observations'][field] = value
            with self.subTest(field=field, value=value):
                self.rejected(directory, 'expected-consent.json', document)
        for task, outcome in [('effect', {'class': 'cancelled', 'cause': 'upstream'}),
                              ('effect', {'class': 'success', 'cause': 'normal'}),
                              ('tidy', {'class': 'success', 'cause': 'normal'}),
                              ('recheck', {'class': 'skipped', 'cause': 'error_skip'}),
                              ('recheck', {'class': 'cancelled', 'cause': 'world_changed'})]:
            directory, document = self.copy_fixture('expected-consent.json', fragment)
            document['observations']['tasks'][task] = outcome
            with self.subTest(task=task, outcome=outcome):
                self.rejected(directory, 'expected-consent.json', document)
        for path, value in [(('tested', 'notes'), 'beta\n'), (('after_gate', 'notes'), 'alpha\n'),
                            (('record',), 'revoked'), (('operator_store',), 'other'),
                            (('now_ms',), 3000), (('answer',), 'denied')]:
            directory, document = self.copy_fixture('expected-consent.json', fragment)
            target = document['given']
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.subTest(path=path, value=value):
                self.rejected(directory, 'expected-consent.json', document)
        directory, document = self.copy_fixture('expected-consent.json', fragment)
        del document['given']['after_gate']
        self.rejected(directory, 'expected-consent.json', document)

    def test_a_record_lets_through_only_the_starts_it_admits(self):
        # The published agent cases are valid as they stand.
        for fragment in ['agents-agent-start-reuses', 'operator-only-agent-start',
                         'agents-seat-start', 'agents-limit-reached', 'agents-operator-start']:
            directory, _ = self.copy_fixture('expected-consent.json', fragment)
            with self.subTest(case=fragment):
                with self.assertRaises(runner.UnsupportedFixture):
                    runner.fixture_door(directory)
        # A start the record does not admit, or a full count, never passes on it.
        for fragment in ['operator-only-agent-start', 'agents-seat-start', 'agents-limit-reached']:
            for field, value in [('reuse', 'applied'), ('re_prompted', False),
                                 ('reuse_attested', 1), ('gated_effects', 1)]:
                directory, document = self.copy_fixture('expected-consent.json', fragment)
                document['observations'][field] = value
                with self.subTest(case=fragment, field=field):
                    self.rejected(directory, 'expected-consent.json', document)
        # A reuse attests who started the run and the count, this run included.
        for field, value in [('started_by', 'operator'), ('runs_used', 0), ('runs_used', 2)]:
            directory, document = self.copy_fixture('expected-consent.json', 'agents-agent-start')
            document['observations'][field] = value
            with self.subTest(field=field, value=value):
                self.rejected(directory, 'expected-consent.json', document)
        directory, document = self.copy_fixture('expected-consent.json', 'agents-agent-start')
        del document['observations']['runs_used']
        self.rejected(directory, 'expected-consent.json', document)
        # The count belongs to a record that admits agents, stays within its limit, and such a
        # case varies no other premise.
        for path, value in [(('runs_counted',), 3), (('runs_limit',), 0), (('runs_limit',), 101),
                            (('started_by',), 'service'), (('record',), 'revoked'),
                            (('operator_store',), 'other'), (('now_ms',), 3000),
                            (('answer',), 'denied'), (('changed',), 'input')]:
            directory, document = self.copy_fixture('expected-consent.json', 'agents-agent-start')
            document['given'][path[0]] = value
            with self.subTest(path=path, value=value):
                self.rejected(directory, 'expected-consent.json', document)
        for key in ['started_by', 'runs_counted', 'runs_limit']:
            directory, document = self.copy_fixture('expected-consent.json', 'agents-agent-start')
            del document['given'][key]
            with self.subTest(missing=key):
                self.rejected(directory, 'expected-consent.json', document)
        directory, document = self.copy_fixture('expected-consent.json', 'operator-only-agent-start')
        document['given']['runs_counted'] = 0
        self.rejected(directory, 'expected-consent.json', document)

    def test_a_changed_workflow_is_a_file_premise(self):
        for fragment in ['workflow-change', 'permits-change']:
            directory, document = self.copy_fixture('expected-consent.json', fragment)
            with self.assertRaises(runner.UnsupportedFixture):
                runner.fixture_door(directory)
            (directory/'changed.nika').write_bytes((directory/'input.nika').read_bytes())
            self.rejected(directory, 'expected-consent.json', document)
            (directory/'changed.nika').unlink()
            self.rejected(directory, 'expected-consent.json', document)
        directory, document = self.copy_fixture('expected-consent.json', 'unchanged-world')
        (directory/'changed.nika').write_text('nika: orphan\n')
        self.rejected(directory, 'expected-consent.json', document)

    def test_a_sibling_mark_is_a_file_premise(self):
        # 037 names a marked sibling: its input carries the mark, or the case is refused.
        directory, document = self.copy_fixture('expected-http.json', 'marked-sibling-is-kept')
        with self.assertRaises(runner.UnsupportedFixture):
            runner.fixture_door(directory)
        unmarked = (directory / 'input.nika').read_text().replace(',\n          "keep_on_failure": true', '')
        self.assertNotIn('keep_on_failure', unmarked)
        (directory / 'input.nika').write_text(unmarked)
        self.rejected(directory, 'expected-http.json', document)
        # 006 names an unmarked sibling: a mark in its input is refused too.
        directory, document = self.copy_fixture('expected-http.json', 'intermediate-status-does-not-admit-final')
        marked = (directory / 'input.nika').read_text().replace(
            '"content": "sibling-control"', '"content": "sibling-control",\n          "keep_on_failure": true')
        self.assertIn('keep_on_failure', marked)
        (directory / 'input.nika').write_text(marked)
        self.rejected(directory, 'expected-http.json', document)

    def test_a_wide_read_reach_is_an_unchanged_world_over_the_whole_project(self):
        fragment = 'wide-read-reach'
        directory, document = self.copy_fixture('expected-consent.json', fragment)
        with self.assertRaises(runner.UnsupportedFixture):
            runner.fixture_door(directory)
        # The engine's own folders stay out of the inventory: the record applies, once.
        for field, value in [('reuse', 'not-applied'), ('re_prompted', True),
                             ('reuse_attested', 0), ('gated_effects', 0), ('new_decisions', 1)]:
            directory, document = self.copy_fixture('expected-consent.json', fragment)
            document['observations'][field] = value
            with self.subTest(field=field):
                self.rejected(directory, 'expected-consent.json', document)
        # The wide reach varies nothing else, and names no other reach: each document below is
        # what that other premise would observe, so only the reach refuses it.
        prompted = {'reuse': 'not-applied', 're_prompted': True, 'new_decisions': 0,
                    'reuse_attested': 0, 'gated_effects': 0}
        refused = dict(prompted, re_prompted=False, new_decisions=1)
        agent = {'started_by': 'agent', 'runs_counted': 0, 'runs_limit': 2}
        for given, observed in [({'changed': 'input'}, prompted), ({'record': 'revoked'}, prompted),
                                ({'operator_store': 'other'}, prompted), ({'now_ms': 3000}, prompted),
                                ({'answer': 'denied'}, refused), ({'reach': 'home'}, None),
                                ({'started_by': 'operator'}, {'started_by': 'operator'}),
                                (dict(agent, record='standing-agents'),
                                 {'started_by': 'agent', 'runs_used': 1})]:
            directory, document = self.copy_fixture('expected-consent.json', fragment)
            document['given'].update(given)
            if 'changed' in given:
                document['given']['tested']['subject'] = 'beta'
            if observed is prompted or observed is refused:
                document['observations'] = dict(observed)
            elif observed is not None:
                document['observations'].update(observed)
            with self.subTest(given=given):
                self.rejected(directory, 'expected-consent.json', document)
        # The reach is a file premise, both ways.
        directory, document = self.copy_fixture('expected-consent.json', fragment)
        (directory/'input.nika').write_text(
            (directory/'input.nika').read_text().replace('"./**"', '"./data/**"'))
        self.rejected(directory, 'expected-consent.json', document)
        directory, document = self.copy_fixture('expected-consent.json', fragment)
        del document['given']['reach']
        self.rejected(directory, 'expected-consent.json', document)
        directory, document = self.copy_fixture('expected-consent.json', 'unchanged-world')
        document['given']['reach'] = 'wide'
        self.rejected(directory, 'expected-consent.json', document)
        directory, document = self.copy_fixture('expected-consent.json', 'unchanged-world')
        document['given']['reach'] = 'data'
        with self.assertRaises(runner.UnsupportedFixture):
            (directory/'expected-consent.json').write_text(json.dumps(document))
            runner.fixture_door(directory)

    def test_published_standing_cases_share_one_granted_world(self):
        def body(path):
            return json.loads(path.read_text().split('\n', 1)[1])
        every = [p.parent for p in fixtures() if p.name == 'expected-consent.json']
        def changed(case):
            return json.loads((case/'expected-consent.json').read_text())['given']['changed']
        def reach(case):
            return json.loads((case/'expected-consent.json').read_text())['given'].get('reach', 'data')
        after = [case for case in every if changed(case) == 'read-file-after-gate']
        wide = [case for case in every if reach(case) == 'wide']
        cases = [case for case in every
                 if changed(case) != 'read-file-after-gate' and reach(case) == 'data']
        given = [json.loads((case/'expected-consent.json').read_text())['given'] for case in cases]
        self.assertEqual(len({(case/'input.nika').read_bytes() for case in cases}), 1)
        # The wide-reach case runs the same workflow, its read grant the whole project.
        self.assertEqual(len(wide), 1)
        widened = body(wide[0]/'input.nika')
        self.assertEqual(body(cases[0]/'input.nika')['permits']['fs']['read'],
                         contracts.READ_REACH['data'])
        self.assertEqual(widened['permits']['fs']['read'], contracts.READ_REACH['wide'])
        narrowed = json.loads(json.dumps(widened))
        narrowed['permits']['fs']['read'] = contracts.READ_REACH['data']
        self.assertEqual(narrowed, body(cases[0]/'input.nika'))
        # The after-gate case runs the same workflow, plus a read after the gate that the write
        # waits on and an unwind of that read.
        self.assertEqual(len(after), 1)
        shared, stopped = body(cases[0]/'input.nika'), body(after[0]/'input.nika')
        self.assertEqual({k: v for k, v in stopped.items() if k != 'tasks'},
                         {k: v for k, v in shared.items() if k != 'tasks'})
        added = {k: v for k, v in stopped['tasks'].items() if k not in shared['tasks']}
        self.assertEqual(set(added), {'recheck', 'tidy'})
        self.assertEqual(added['recheck']['invoke'], shared['tasks']['notes']['invoke'])
        self.assertEqual(added['tidy']['after'], {'recheck': 'unwind'})
        # The write is the shared one, waiting on the read after the gate through one more input.
        effect = json.loads(json.dumps(shared['tasks']['effect']))
        effect['with']['notes'] = '${{ tasks.recheck.output }}'
        self.assertEqual({k: v for k, v in stopped['tasks'].items() if k not in added},
                         dict(shared['tasks'], effect=effect))
        self.assertEqual(sorted(g['changed'] for g in given if g['changed'] != 'none'),
                         sorted(contracts.WORLD_CHANGES))
        self.assertEqual(sum(g['operator_store'] == 'other' for g in given), 1)
        self.assertEqual(sum(g['record'] == 'revoked' for g in given), 1)
        self.assertEqual(sum(g['answer'] == 'denied' for g in given), 1)
        self.assertEqual(sum(g['now_ms'] > g['expires_ms'] for g in given), 1)
        self.assertEqual(sum(g == dict(given[0], changed='none', tested=contracts.GRANTED_WORLD,
                                       operator_store='same', now_ms=1000) for g in given), 1)
        for case, change in zip(cases, given):
            if change['changed'] in {'workflow', 'permits'}:
                granted, tested = body(case/'input.nika'), body(case/'changed.nika')
                same_permits = granted['permits'] == tested['permits']
                same_rest = ({k: v for k, v in granted.items() if k != 'permits'}
                             == {k: v for k, v in tested.items() if k != 'permits'})
                with self.subTest(case=case.name):
                    self.assertEqual((same_permits, same_rest),
                                     (change['changed'] == 'workflow', change['changed'] == 'permits'))
                    # A formatting-only edit parses to the same document: the workflow case
                    # must change what a task means, the floor the world hash binds.
                    self.assertEqual(granted['tasks'] != tested['tasks'],
                                     change['changed'] == 'workflow')

    def test_refusal_cannot_send_and_success_cannot_retry(self):
        for fragment, field, value in [('resolved-null', 'requests', 1),
                                       ('agent-resolved', 'attempts', 1),
                                       ('accepted-status-retains', 'attempts', 2),
                                       ('accepted-status-retains', 'sibling', 'quarantined')]:
            directory, document = self.copy_fixture('expected-http.json', fragment)
            document['observations'][field] = value
            self.rejected(directory, 'expected-http.json', document)

    def test_transport_does_not_fabricate_status_or_route(self):
        directory, document = self.copy_fixture('expected-http.json', 'unknown-final-route')
        document['observations']['output']['url'] = 'https://example.test/probe'
        self.rejected(directory, 'expected-http.json', document)
        directory, document = self.copy_fixture('expected-http.json', 'keyless-transport')
        document['observations']['error']['status_code'] = 503
        self.rejected(directory, 'expected-http.json', document)
        directory, document = self.copy_fixture('expected-http.json', 'keyless-transport')
        document['observations']['error']['transient'] = True
        self.rejected(directory, 'expected-http.json', document)

    def test_compose_admission_is_separate_from_execution_and_findings(self):
        for fragment, field, value in [('effectful', 'draft_effects', 1),
                                       ('missing-child', 'child_reads', 1),
                                       ('secret-flow', 'valid', False),
                                       ('secret-flow', 'secret_findings', 'zero')]:
            directory, document = self.copy_fixture('expected-compose.json', fragment)
            document['observations'][field] = value
            self.rejected(directory, 'expected-compose.json', document)
        directory, document = self.copy_fixture('expected-compose.json', 'missing-child')
        (directory/'absent-child.nika').write_text('nika: present\ntasks: {}\n')
        self.rejected(directory, 'expected-compose.json', document)

    def test_export_cannot_skip_a_surface_or_claim_a_task_value(self):
        for field, value in [('secret_occurrences', 1), ('derived_value', 'true'),
                             ('surfaces', ['stdout']), ('public_sentinel', 'redacted')]:
            directory, document = self.copy_fixture('expected-export.json', 'derived')
            document['observations'][field] = value
            self.rejected(directory, 'expected-export.json', document)
        directory, document = self.copy_fixture('expected-export.json', 'identity')
        document['observations']['allowed_outcomes'] = ['delivered']
        self.rejected(directory, 'expected-export.json', document)

    def test_layout_does_not_hide_or_escape_an_assertion(self):
        directory, document = self.copy_fixture('expected-compose.json')
        document['input'] = '../draft.nika'
        self.rejected(directory, 'expected-compose.json', document)
        directory, document = self.copy_fixture('expected-approval.json')
        (directory/'input.nika').unlink()
        self.rejected(directory, 'expected-approval.json', document)
        directory, document = self.copy_fixture('expected-approval.json')
        (directory/'run.json').write_text('{}')
        self.rejected(directory, 'expected-approval.json', document)
        directory, document = self.copy_fixture('expected-approval.json')
        (directory/'expected-run.json').write_text('{}')
        with self.assertRaises(runner.InvalidFixture):
            runner.fixture_door(directory)

    def test_sweep_collects_every_door_and_keeps_nonzero(self):
        for index, path in enumerate(fixtures()):
            shutil.copytree(path.parent, self.root / str(index))
        output = io.StringIO()
        with patch.object(runner, 'RUNTIME', self.root), contextlib.redirect_stdout(output):
            code = runner.main(['runtime-differential.py'])
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue().count('UNSUPPORTED  '), len(fixtures()))
        self.assertIn('0 agree', output.getvalue())
        self.mock_process.assert_not_called()

    def test_sweep_reports_an_orphan_draft_and_an_invalid_contract(self):
        orphan = self.root/'orphan'; orphan.mkdir(); (orphan/'draft.nika').write_text('nika: orphan\n')
        directory, document = self.copy_fixture('expected-export.json')
        document['unknown'] = 1; (directory/'expected-export.json').write_text(json.dumps(document))
        output = io.StringIO()
        with patch.object(runner, 'RUNTIME', self.root), contextlib.redirect_stdout(output):
            code = runner.main(['runtime-differential.py'])
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue().count('FIXTURE-ERROR  '), 2)
        self.assertNotIn('UNSUPPORTED  ', output.getvalue())
        self.mock_process.assert_not_called()


if __name__ == '__main__':
    unittest.main()
