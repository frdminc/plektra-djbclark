import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


catalog = module('ci_tests', SCRIPTS / 'ci-tests.py')
lint = module('check_lint', SCRIPTS / 'check-lint.py')
onnx = module('ci_onnx_jni', SCRIPTS / 'ci-onnx-jni.py')


class OnnxJniGuardTest(unittest.TestCase):
    def test_requires_defined_jni_overloads_after_minification(self):
        constructors = [
            'M d 1\t1\t51\tai.onnxruntime.OnnxTensor <init>(long,long,ai.onnxruntime.TensorInfo)',
            'M d 1\t1\t127\tai.onnxruntime.TensorInfo <init>(long[],java.lang.String[],int)',
            'M d 1\t1\t48\tai.onnxruntime.OrtException <init>(int,java.lang.String)',
        ]
        onnx.check_constructors(constructors)
        for missing in constructors:
            stripped = [
                'C d 10\t10\t2022\tai.onnxruntime.OnnxTensor',
                'M d 1\t1\t55\tai.onnxruntime.OnnxTensor <init>(long,long,ai.onnxruntime.TensorInfo,java.nio.Buffer,boolean)',
                missing.replace('M d ', 'M r '),
            ] + [line for line in constructors if line != missing]
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, 'Missing ONNX'):
                onnx.check_constructors(stripped)


class CatalogGuardTest(unittest.TestCase):
    def test_duplicate_stale_and_reserved_assignments_fail(self):
        found = {'unit': {'example.SampleTest': 'test'}, 'instrumented': {}}
        for topics in ({'editing': []},
                       {'unsorted': ['example.SampleTest']},
                       {'editing': ['example.SampleTest'], 'ui': ['example.SampleTest']},
                       {'editing': ['example.SampleTest', 'example.RemovedTest']}):
            with self.subTest(topics=topics), self.assertRaises(ValueError):
                catalog.validate({'unit': topics, 'instrumented': {}}, found)

    def test_new_classes_run_once_in_unsorted_until_maintainer_assigns_them(self):
        found = {'unit': {'example.SampleTest': 'test', 'example.NewTest': 'testDebug'},
                 'instrumented': {'example.DeviceTest': 'androidTest'}}
        curated = {'unit': {'editing': ['example.SampleTest']}, 'instrumented': {}}
        catalog.validate(curated, found)
        self.assertEqual(['example.NewTest'], catalog.resolved_topics(curated, found)['unsorted'])
        self.assertEqual(['example.DeviceTest'],
                         catalog.resolved_topics(curated, found, 'instrumented')['unsorted'])
        curated['unit']['editing'].append('example.NewTest')
        catalog.validate(curated, found)
        self.assertEqual([], catalog.resolved_topics(curated, found)['unsorted'])

    def test_unsorted_cli_selects_only_new_tests_and_propagates_failures(self):
        found = {'unit': {'example.SampleTest': 'test', 'example.NewTest': 'testDebug'},
                 'instrumented': {}}
        curated = {'unit': {'editing': ['example.SampleTest']}, 'instrumented': {}}
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(catalog, 'ROOT', Path(tmp)), \
                patch.object(catalog, 'discover', return_value=found), \
                patch.object(catalog.json, 'loads', return_value=curated), \
                patch.object(catalog.subprocess, 'run') as run, \
                patch('sys.argv', ['ci-tests.py', 'run', '--topic', 'unsorted']):
            def execute(command, **kwargs):
                self.assertEqual(['example.NewTest'],
                                 [command[i + 1] for i, arg in enumerate(command) if arg == '--tests'])
                directory = Path(tmp) / 'app/build/test-results/testStableDebugUnitTest'
                directory.mkdir(parents=True)
                (directory / 'TEST-new.xml').write_text(
                    '<testsuite name="example.NewTest" tests="1" failures="1"/>')
                return type('Result', (), {'returncode': 1})()
            run.side_effect = execute
            self.assertEqual(1, catalog.main())
            run.assert_called_once()
            # No Gradle invocation when the remainder is empty, including release filtering.
            curated['unit']['editing'].append('example.NewTest')
            run.reset_mock()
            self.assertEqual(0, catalog.main())
            run.assert_not_called()
            curated['unit']['editing'].pop()
            with patch('sys.argv', ['ci-tests.py', 'run', '--topic', 'unsorted',
                                    '--variant', 'StableRelease']):
                self.assertEqual(0, catalog.main())
                run.assert_not_called()

    def test_inherited_test_without_annotations_is_discovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'app/src/test/java/InheritedTest.kt'
            path.parent.mkdir(parents=True)
            path.write_text('package example\nclass InheritedTest : BaseChecks()\n')
            self.assertEqual({'example.InheritedTest': 'test'}, catalog.discover(Path(tmp))['unit'])

    def test_empty_partial_unexpected_and_failed_reports_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for xml in (None,
                        '<testsuite name="example.OtherTest" tests="1"/>',
                        '<testsuite name="example.SampleTest" tests="0"/>',
                        '<testsuite name="example.SampleTest" tests="1" skipped="1"/>',
                        '<testsuite name="example.SampleTest" tests="1" failures="1"/>'):
                report = directory / 'TEST-example.SampleTest.xml'
                if xml:
                    report.write_text(xml)
                with self.subTest(xml=xml), self.assertRaises(ValueError):
                    catalog.verify_results(directory, ['example.SampleTest'])
            report.write_text('<testsuite name="example.SampleTest" tests="2" skipped="1"/>')
            self.assertIn('2 tests, 1 skipped', catalog.verify_results(directory, ['example.SampleTest']))

    def test_opt_in_skipped_eval_classes_require_tests_and_zero_failures(self):
        opt_in = next(iter(catalog.OPT_IN_SKIPPED))
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            report = directory / f'TEST-{opt_in}.xml'
            report.write_text(f'<testsuite name="{opt_in}" tests="2" skipped="2"/>')
            self.assertIn('2 tests, 2 skipped', catalog.verify_results(directory, [opt_in]))
            for bad_xml in (
                f'<testsuite name="{opt_in}" tests="0" skipped="0"/>',
                f'<testsuite name="{opt_in}" tests="2" skipped="1" failures="1"/>',
            ):
                report.write_text(bad_xml)
                with self.subTest(bad_xml=bad_xml), self.assertRaises(ValueError):
                    catalog.verify_results(directory, [opt_in])

    def test_required_age_interop_cannot_hide_behind_passing_tests(self):
        cls, method = catalog.AGE_TEST
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', PLEKTRA_REQUIRE_AGE_CLI='true'):
            path = Path(tmp) / 'TEST-age.xml'
            path.write_text(f'<testsuite name="{cls}" tests="2" skipped="1"><testcase name="other"/>'
                            f'<testcase name="{method}"><skipped/></testcase></testsuite>')
            with self.assertRaisesRegex(ValueError, 'age CLI'):
                catalog.verify_results(path.parent, [cls])
            path.write_text(path.read_text().replace('<skipped/>', '').replace('skipped="1"', 'skipped="0"'))
            catalog.verify_results(path.parent, [cls])

    def test_require_v3_models_rejects_missing_or_skipped_model_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            expected = sorted({cls for cls, _ in catalog.V3_MODEL_TESTS})
            by_class = {}
            for cls, method in catalog.V3_MODEL_TESTS:
                by_class.setdefault(cls, []).append(method)
            for cls, methods in by_class.items():
                cases = ''.join(f'<testcase classname="{cls}" name="{m}"/>' for m in methods)
                (directory / f'TEST-{cls}.xml').write_text(
                    f'<testsuite name="{cls}" tests="{len(methods)}">{cases}</testsuite>')
            summary = catalog.verify_results(directory, expected, require_v3_models=True)
            self.assertIn('9 v3 model tests verified', summary)

            # Skipping any single v3 model test must fail closed.
            first_cls, first_method = catalog.V3_MODEL_TESTS[0]
            xml_path = directory / f'TEST-{first_cls}.xml'
            xml_path.write_text(
                f'<testsuite name="{first_cls}" tests="2" skipped="1">'
                f'<testcase classname="{first_cls}" name="otherTest"/>'
                f'<testcase classname="{first_cls}" name="{first_method}"><skipped/></testcase>'
                f'</testsuite>')
            with self.assertRaisesRegex(ValueError, first_method):
                catalog.verify_results(directory, expected, require_v3_models=True)

            # Requesting --require-v3-models without the v3 classes in selection must fail.
            other_dir = directory / 'other'
            other_dir.mkdir()
            (other_dir / 'TEST-example.OtherTest.xml').write_text('<testsuite name="example.OtherTest" tests="1"/>')
            with self.assertRaisesRegex(ValueError, 'not in selection'):
                catalog.verify_results(other_dir, ['example.OtherTest'], require_v3_models=True)

    def test_multi_topic_and_targeted_class_cli_invoke_gradle_once(self):
        found = {
            'unit': {
                'example.SpeechTest': 'test',
                'example.EditTest': 'test',
                'example.DebugOnlyTest': 'testDebug',
            },
            'instrumented': {},
        }
        curated = {
            'unit': {
                'speech': ['example.SpeechTest'],
                'editing': ['example.EditTest', 'example.DebugOnlyTest'],
            },
            'instrumented': {},
        }
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(catalog, 'ROOT', Path(tmp)), \
                patch.object(catalog, 'discover', return_value=found), \
                patch.object(catalog.json, 'loads', return_value=curated), \
                patch.object(catalog.subprocess, 'run') as run:
            def execute(command, **kwargs):
                selected = [command[i + 1] for i, arg in enumerate(command) if arg == '--tests']
                task = command[1].split(':')[-1]
                directory = Path(tmp) / 'app/build/test-results' / task
                directory.mkdir(parents=True)
                for cls in selected:
                    (directory / f'TEST-{cls}.xml').write_text(f'<testsuite name="{cls}" tests="1"/>')
                return type('Result', (), {'returncode': 0})()
            run.side_effect = execute
            with patch('sys.argv', ['ci-tests.py', 'run', '--topics', 'speech,editing,unsorted']):
                self.assertEqual(0, catalog.main())
            run.assert_called_once()
            cmd = run.call_args.args[0]
            self.assertEqual(
                ['example.SpeechTest', 'example.EditTest', 'example.DebugOnlyTest'],
                [cmd[i + 1] for i, arg in enumerate(cmd) if arg == '--tests'])

            run.reset_mock()
            with patch('sys.argv', ['ci-tests.py', 'run', '--variant', 'NightlyRelease',
                                    '--class', 'example.SpeechTest', '--class', 'example.DebugOnlyTest']):
                self.assertEqual(0, catalog.main())
            run.assert_called_once()
            cmd = run.call_args.args[0]
            self.assertEqual(':app:testNightlyReleaseUnitTest', cmd[1])
            self.assertEqual(['example.SpeechTest'],
                             [cmd[i + 1] for i, arg in enumerate(cmd) if arg == '--tests'])


class LintGuardTest(unittest.TestCase):
    def test_lint_paths_are_portable_and_source_changes_are_new_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / 'lint.xml'
            def finding(path, source):
                report.write_text(f'<issues><issue id="Rule" severity="Error" message="Problem" errorLine1="{source}"><location file="{path}"/></issue></issues>')
                return lint.findings(report)
            before = finding('/Users/dev/project/app/src/main/Example.kt', 'oldCall()')
            self.assertEqual(before, finding('/home/runner/project/app/src/main/Example.kt', 'oldCall()'))
            self.assertEqual(1, sum((finding('/home/runner/project/app/src/main/Example.kt', 'newCall()') - before).values()))

    def test_line_moves_keep_identity_but_additional_errors_are_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / 'lint.xml'
            def findings(line, extra=''):
                report.write_text('<issues><issue id="MissingPermission" severity="Error" message="Permission required">'
                                  f'<location file="src/main/Example.kt" line="{line}"/></issue>{extra}</issues>')
                return lint.findings(report)
            before = findings(10)
            self.assertEqual(before, findings(20))
            duplicate = '<issue id="MissingPermission" severity="Error" message="Permission required"><location file="src/main/Example.kt" line="30"/></issue>'
            self.assertEqual(1, sum((findings(20, duplicate) - before).values()))
            changed = '<issue id="NewIssue" severity="Fatal" message="New failure"><location file="src/main/New.kt"/></issue>'
            self.assertEqual(1, sum((findings(20, changed) - before).values()))


paths = module('ci_paths', SCRIPTS / 'ci-paths.py')
variants = module('ci_variants', SCRIPTS / 'ci-variants.py')
lm_bundles = module('ci_lm_bundles', SCRIPTS / 'ci-lm-bundles.py')


class PathSelectionTest(unittest.TestCase):
    def test_only_clear_documentation_skips_android(self):
        self.assertEqual((False, False), paths.selection(['README.md', 'docs/setup.md']))
        self.assertEqual((False, False), paths.selection(['README.md', 'qa/README.md', 'qa/plektra_qa/screen_gate.py']))
        doc_plan = paths.plan(['README.md', 'docs/setup.md'], event='pull_request')
        self.assertFalse(doc_plan['android'])
        self.assertEqual([], doc_plan['shards'])
        for changed in ([], ['new/unknown.file'], ['app/src/main/README.md'], ['CMakeLists.txt'],
                        ['qa'], ['qa/README.md', 'app/src/main/Example.kt'],
                        ['README.md', 'app/src/main/Example.kt']):
            with self.subTest(changed=changed):
                self.assertTrue(paths.selection(changed)[0])

    def test_release_sources_rules_dependencies_and_toolchain_build_minified_release(self):
        for changed in ('app/src/release/DebugShowcaseExport.kt', 'app/proguard-rules.pro',
                        'gradle/libs.versions.toml', 'app/build.gradle.kts', 'gradle.properties',
                        'gradle/wrapper/gradle-wrapper.properties', '.github/workflows/ci.yml',
                        'app/src/main/java/rocks/pkb/plektra/core/suggestions/OnnxLmReranker.kt'):
            with self.subTest(changed=changed):
                self.assertEqual((True, True), paths.selection([changed]))
        self.assertEqual((True, False), paths.selection(['app/src/main/Example.kt']))

    def test_focused_pr_selects_complete_affected_topics_without_full_suite(self):
        speech = paths.plan(['app/src/main/java/rocks/pkb/plektra/inputmethod/speech/SpeechApiClient.kt'],
                            event='pull_request')
        self.assertTrue(speech['android'])
        self.assertFalse(speech['full'])
        self.assertFalse(speech['v3_models'])
        self.assertEqual(['speech', 'unsorted'], speech['topics'])
        self.assertEqual(1, len(speech['shards']))
        self.assertEqual('speech,unsorted', speech['shards'][0]['topics'])

        backup = paths.plan(['app/src/main/java/rocks/pkb/plektra/backup/ZipHelper.kt'], event='pull_request')
        self.assertFalse(backup['full'])
        self.assertEqual(['data-backup', 'unsorted'], backup['topics'])
        self.assertTrue(backup['shards'][0]['needs_age'])

    def test_model_changes_require_v3_models_on_suggestions_shard(self):
        for changed in (
            ['app/src/main/assets/common/model_catalog.json'],
            ['app/src/main/java/rocks/pkb/plektra/inputmethod/suggestions/SuggestionButtonHandler.kt'],
            ['app/src/main/java/rocks/pkb/plektra/core/suggestions/ByteLevelBpeTokenizer.kt'],
            ['app/src/test/java/rocks/pkb/plektra/core/suggestions/StatelessWordScorerTest.kt'],
        ):
            with self.subTest(changed=changed):
                p = paths.plan(changed, event='pull_request')
                self.assertTrue(p['android'])
                self.assertTrue(p['v3_models'])
                self.assertIn('suggestions', p['topics'])
                v3_shards = [s for s in p['shards'] if s['v3_models']]
                self.assertEqual(1, len(v3_shards))
                self.assertIn('suggestions', v3_shards[0]['topics'].split(','))

    def test_shared_risks_unknown_paths_main_and_manual_dispatch_run_full_with_v3(self):
        for event, changed in (
            ('pull_request', ['app/src/main/java/rocks/pkb/plektra/backup/BackupManager.kt']),
            ('pull_request', ['app/src/main/java/rocks/pkb/plektra/backup/BackupContract.kt']),
            ('workflow_dispatch', ['README.md']),
            ('pull_request', ['app/src/main/java/rocks/pkb/plektra/SettingsManager.kt']),
            ('pull_request', ['app/src/main/java/rocks/pkb/plektra/inputmethod/PhysicalKeyboardInputMethodService.kt']),
            ('pull_request', ['app/src/main/res/values/strings.xml']),
            ('pull_request', ['new/unknown.file']),
            ('push', ['app/src/main/java/rocks/pkb/plektra/inputmethod/speech/SpeechApiClient.kt']),
            ('workflow_dispatch', ['app/src/main/java/rocks/pkb/plektra/inputmethod/speech/SpeechApiClient.kt']),
        ):
            with self.subTest(event=event, changed=changed):
                p = paths.plan(changed, event=event)
                self.assertTrue(p['full'])
                self.assertTrue(p['v3_models'])
                self.assertEqual(3, len(p['shards']))
                self.assertEqual(1, sum(1 for s in p['shards'] if s['v3_models']))


class LmBundlesGuardTest(unittest.TestCase):
    def _write_catalog(self, directory, payload=b'zip-bytes'):
        import hashlib, json
        digest = hashlib.sha256(payload).hexdigest()
        cat_path = directory / 'model_catalog.json'
        cat_path.write_text(json.dumps({
            'schemaVersion': 1,
            'releaseTag': 'v3',
            'items': [{
                'id': 'de_en',
                'filename': 'plektra_lm_de_en.zip',
                'url': 'https://example.invalid/v3/plektra_lm_de_en.zip',
                'bytes': len(payload),
                'sha256': digest,
            }],
        }), encoding='utf-8')
        return cat_path, digest

    def test_env_dir_verifies_offline_and_fails_closed_on_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = b'verified-model-bundle'
            cat_path, digest = self._write_catalog(root, payload)
            bundles = root / 'local-bundles'
            bundles.mkdir()
            (bundles / 'plektra_lm_de_en.zip').write_bytes(payload)
            (bundles / 'plektra_lm_de_en.zip.sha256').write_text(f'{digest}  plektra_lm_de_en.zip\n')
            resolved = lm_bundles.ensure_bundles(
                cat_path, env={'PLEKTRA_LM_BUNDLES_DIR': str(bundles)},
                opener=lambda *a, **kw: self.fail('must not access network'))
            self.assertEqual(bundles.resolve(), resolved)

            (bundles / 'plektra_lm_de_en.zip').write_bytes(b'X' * len(payload))
            with self.assertRaisesRegex(ValueError, 'Missing or invalid v3 model bundle'):
                lm_bundles.ensure_bundles(cat_path, env={'PLEKTRA_LM_BUNDLES_DIR': str(bundles)})

    def test_cache_download_verifies_sha256_and_reuses_cache(self):
        import io
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = b'downloaded-model-zip'
            cat_path, digest = self._write_catalog(root, payload)
            cache = root / 'cache'
            calls = []

            class FakeResponse(io.BytesIO):
                def __enter__(self): return self
                def __exit__(self, *args): self.close()

            def fake_open(req, timeout=120):
                calls.append(req.full_url)
                return FakeResponse(data_to_serve)

            data_to_serve = b'corrupt'
            with self.assertRaisesRegex(ValueError, 'Size mismatch'):
                lm_bundles.ensure_bundles(cat_path, cache_dir=cache, env={}, opener=fake_open)
            self.assertFalse((cache / 'plektra_lm_de_en.zip').exists())

            data_to_serve = b'X' * len(payload)
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                lm_bundles.ensure_bundles(cat_path, cache_dir=cache, env={}, opener=fake_open)
            self.assertFalse((cache / 'plektra_lm_de_en.zip').exists())

            calls.clear()
            data_to_serve = payload
            resolved = lm_bundles.ensure_bundles(cat_path, cache_dir=cache, env={}, opener=fake_open)
            self.assertEqual(cache.resolve(), resolved)
            self.assertEqual(1, len(calls))
            self.assertIn(digest, (cache / 'plektra_lm_de_en.zip.sha256').read_text())

            # Second call hits cache without network.
            resolved2 = lm_bundles.ensure_bundles(
                cat_path, cache_dir=cache, env={},
                opener=lambda *a, **kw: self.fail('expected cache hit'))
            self.assertEqual(cache.resolve(), resolved2)


class DuplicateReportTest(unittest.TestCase):
    def test_duplicate_suite_names_fail_even_with_different_file_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in ('first', 'second'):
                (directory / f'TEST-{name}.xml').write_text('<testsuite name="example.SampleTest" tests="1"/>')
            with self.assertRaisesRegex(ValueError, 'duplicate='):
                catalog.verify_results(directory, ['example.SampleTest'])


class WorkflowTopicTest(unittest.TestCase):
    def test_real_workflow_and_shard_coverage_validate(self):
        import json
        real_catalog = json.loads((SCRIPTS.parent / 'ci/test-topics.json').read_text())
        real_workflow = (SCRIPTS.parent / '.github/workflows/ci.yml').read_text()
        catalog.validate_workflow(real_catalog, real_workflow)
        for snippet in ('scripts/ci-paths.py', 'scripts/ci-lm-bundles.py', '--require-v3-models'):
            with self.subTest(removed=snippet), self.assertRaises(ValueError):
                catalog.validate_workflow(real_catalog, real_workflow.replace(snippet, ''))


class VariantContractTest(unittest.TestCase):
    EXPECTED_VARIANTS = {
        ('stable', 'release'): ('rocks.pkb.plektra', 'Plektra'),
        ('stable', 'debug'): ('rocks.pkb.plektra.djb', 'Plektra djb'),
        ('nightly', 'release'): ('rocks.pkb.plektra.nightly', 'Plektra Nightly'),
        ('nightly', 'debug'): ('rocks.pkb.plektra.nightly.djb', 'Plektra djb'),
        ('playStable', 'release'): ('rocks.pkb.plektra.unsovereign', 'Plektra'),
        ('playStable', 'debug'): ('rocks.pkb.plektra.unsovereign.djb', 'Plektra djb'),
        ('playNightly', 'release'): ('rocks.pkb.plektra.unsovereign.nightly', 'Plektra Nightly'),
        ('playNightly', 'debug'): ('rocks.pkb.plektra.unsovereign.nightly.djb', 'Plektra djb'),
        ('stableNoAccessibility', 'release'): ('rocks.pkb.plektra', 'Plektra'),
        ('stableNoAccessibility', 'debug'): ('rocks.pkb.plektra.djb', 'Plektra djb'),
        ('nightlyNoAccessibility', 'release'): ('rocks.pkb.plektra.nightly', 'Plektra Nightly'),
        ('nightlyNoAccessibility', 'debug'): ('rocks.pkb.plektra.nightly.djb', 'Plektra djb'),
    }

    def fixture(self, flavor='stable', build_type='release', *, fdroid=True):
        import xml.etree.ElementTree as ET
        package, label = self.EXPECTED_VARIANTS[(flavor, build_type)]
        nightly = 'nightly' in flavor.lower()
        play = flavor.startswith('play')
        accessibility = 'NoAccessibility' not in flavor
        icon = '@mipmap/ic_launcher_nightly' if nightly else '@mipmap/ic_launcher'
        version_name = '26.11-nightly' if nightly else '26.11'
        config = {
            'APPLICATION_ID': package, 'BUILD_TYPE': build_type, 'FLAVOR': flavor,
            'RELEASE_CHANNEL': 'nightly' if nightly else 'stable',
            'DISTRIBUTION_CHANNEL': 'play' if play else 'direct',
            'IS_FDROID_BUILD': fdroid and not play,
            'ENABLE_GITHUB_UPDATE_CHECKS': not (fdroid or play),
            'ENABLE_ACCESSIBILITY_SERVICE': accessibility,
            'APK_VARIANT': 'full' if accessibility else 'no-accessibility',
            'GITHUB_REPOSITORY': 'pkb-rocks/plektra', 'VERSION_NAME': version_name, 'VERSION_CODE': 26110000,
        }
        accessibility_service = (
            '<service android:name="rocks.pkb.plektra.inputmethod.ClicksLauncherButtonAccessibilityService"/>'
            if accessibility else ''
        )
        manifest = ET.fromstring(f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
            package="{package}" android:versionName="{version_name}" android:versionCode="26110000">
            <application android:label="{label}" android:icon="{icon}" android:roundIcon="{icon}_round">
            <service android:name="rocks.pkb.plektra.inputmethod.PhysicalKeyboardInputMethodService"
                android:permission="android.permission.BIND_INPUT_METHOD" android:label="{label}"/>
            {accessibility_service}
            <provider android:name="rikka.shizuku.ShizukuProvider" android:authorities="{package}.shizuku"/>
            <provider android:name="androidx.core.content.FileProvider" android:authorities="{package}.fileprovider"/>
            </application></manifest>''')
        enabled = 'BlueLauncherAlias' if nightly else 'OrangeLauncherAlias'
        for name, alias_icon in [('OrangeLauncherAlias', 'ic_launcher'), ('OpenOrangeLauncherAlias', 'ic_launcher_open'),
                                 ('BlueLauncherAlias', 'ic_launcher_nightly'), ('OpenBlueLauncherAlias', 'ic_launcher_nightly_open')]:
            ET.SubElement(manifest.find('application'), 'activity-alias', {
                variants.ANDROID + 'name': 'rocks.pkb.plektra.' + name,
                variants.ANDROID + 'enabled': str(name == enabled).lower(),
                variants.ANDROID + 'label': label,
                variants.ANDROID + 'icon': '@mipmap/' + alias_icon,
                variants.ANDROID + 'roundIcon': '@mipmap/' + alias_icon + '_round',
                variants.ANDROID + 'targetActivity': 'rocks.pkb.plektra.MainActivity'})
        return config, manifest

    def test_configuration_manifest_and_overlay_regressions_fail(self):
        config, manifest = self.fixture()
        variants.check_contract(config, manifest, 'stable', 'release')
        for field, value in [('ENABLE_GITHUB_UPDATE_CHECKS', True), ('APPLICATION_ID', 'wrong'),
                             ('APPLICATION_ID', 'rocks.pkb.plektra.djb'),
                             ('ENABLE_ACCESSIBILITY_SERVICE', False), ('IS_FDROID_BUILD', False)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                variants.check_contract(dict(config, **{field: value}), manifest, 'stable', 'release')
        for mutation in ('package', 'djb_package', 'app_label_djb', 'ime_label_djb', 'alias_label_djb',
                         'djb_shizuku', 'djb_fileprovider', 'missing_provider',
                         'version', 'accessibility', 'alias'):
            config, manifest = self.fixture()
            if mutation == 'package':
                manifest.set('package', 'wrong')
            elif mutation == 'djb_package':
                manifest.set('package', 'rocks.pkb.plektra.djb')
            elif mutation == 'app_label_djb':
                manifest.find('application').set(variants.ANDROID + 'label', 'Plektra djb')
            elif mutation == 'ime_label_djb':
                manifest.findall('application/service')[0].set(variants.ANDROID + 'label', 'Plektra djb')
            elif mutation == 'alias_label_djb':
                manifest.find('application/activity-alias').set(variants.ANDROID + 'label', 'Plektra djb')
            elif mutation == 'djb_shizuku':
                manifest.findall('application/provider')[0].set(variants.ANDROID + 'authorities', 'rocks.pkb.plektra.djb.shizuku')
            elif mutation == 'djb_fileprovider':
                manifest.findall('application/provider')[1].set(variants.ANDROID + 'authorities', 'rocks.pkb.plektra.djb.fileprovider')
            elif mutation == 'missing_provider':
                manifest.find('application').remove(manifest.findall('application/provider')[1])
            elif mutation == 'version':
                manifest.set(variants.ANDROID + 'versionCode', '1')
            elif mutation == 'accessibility':
                manifest.find('application').remove(manifest.findall('application/service')[1])
            else:
                manifest.find('application/activity-alias').set(variants.ANDROID + 'enabled', 'false')
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                variants.check_contract(config, manifest, 'stable', 'release')

    def test_all_twelve_variants_and_fork_debug_contract(self):
        self.assertEqual(12, len(self.EXPECTED_VARIANTS))
        for (flavor, build_type), _expected in self.EXPECTED_VARIANTS.items():
            for fdroid in (True, False):
                config, manifest = self.fixture(flavor, build_type, fdroid=fdroid)
                with self.subTest(flavor=flavor, build_type=build_type, fdroid=fdroid):
                    variants.check_contract(config, manifest, flavor, build_type, fdroid=fdroid)
        # Non-fdroid mode still requires GitHub update checks on direct builds when requested explicitly.
        non_fdroid_config, non_fdroid_manifest = self.fixture('stable', 'release', fdroid=False)
        with self.assertRaises(ValueError):
            variants.check_contract(dict(non_fdroid_config, ENABLE_GITHUB_UPDATE_CHECKS=False),
                                    non_fdroid_manifest, 'stable', 'release', fdroid=False)
        # Play flavors stay IS_FDROID_BUILD=False even when fdroid=True.
        play_config, play_manifest = self.fixture('playStable', 'release', fdroid=True)
        with self.assertRaises(ValueError):
            variants.check_contract(dict(play_config, IS_FDROID_BUILD=True),
                                    play_manifest, 'playStable', 'release', fdroid=True)
        # Upstream (un-suffixed) package, label, or provider authority must fail for fork debug builds.
        config, manifest = self.fixture('stable', 'debug')
        with self.assertRaises(ValueError):
            variants.check_contract(dict(config, APPLICATION_ID='rocks.pkb.plektra'), manifest, 'stable', 'debug')
        for mutation in ('app_label', 'ime_label', 'alias_label', 'shizuku_authority', 'fileprovider_authority'):
            config, manifest = self.fixture('stable', 'debug')
            if mutation == 'app_label':
                manifest.find('application').set(variants.ANDROID + 'label', 'Plektra')
            elif mutation == 'ime_label':
                manifest.findall('application/service')[0].set(variants.ANDROID + 'label', 'Plektra')
            elif mutation == 'alias_label':
                manifest.find('application/activity-alias').set(variants.ANDROID + 'label', 'Plektra')
            elif mutation == 'shizuku_authority':
                manifest.findall('application/provider')[0].set(variants.ANDROID + 'authorities', 'rocks.pkb.plektra.shizuku')
            else:
                manifest.findall('application/provider')[1].set(variants.ANDROID + 'authorities', 'rocks.pkb.plektra.fileprovider')
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                variants.check_contract(config, manifest, 'stable', 'debug')

    def test_main_enforces_fork_fdroid_default_and_explicit_overrides(self):
        import xml.etree.ElementTree as ET

        def write_generated(root, fdroid):
            for flavor in variants.FLAVORS:
                for kind in ('debug', 'release'):
                    config, manifest = self.fixture(flavor, kind, fdroid=fdroid)
                    cfg_path = root / f'app/build/generated/source/buildConfig/{flavor}/{kind}/rocks/pkb/plektra/BuildConfig.java'
                    cfg_path.parent.mkdir(parents=True, exist_ok=True)
                    lines = []
                    for key, value in config.items():
                        if isinstance(value, bool):
                            lines.append(f'public static final boolean {key} = {str(value).lower()};')
                        elif isinstance(value, int):
                            lines.append(f'public static final int {key} = {value};')
                        else:
                            lines.append(f'public static final String {key} = "{value}";')
                    cfg_path.write_text('\n'.join(lines))
                    variant = flavor + kind.title()
                    manifest_path = (
                        root / f'app/build/intermediates/merged_manifest/{variant}'
                        f'/process{variant[0].upper() + variant[1:]}MainManifest/AndroidManifest.xml'
                    )
                    manifest_path.parent.mkdir(parents=True, exist_ok=True)
                    ET.ElementTree(manifest).write(manifest_path, encoding='utf-8', xml_declaration=True)

        for argv, expect_fdroid, expect_flag in (
            (['ci-variants.py'], True, None),
            (['ci-variants.py', '--fdroid'], True, '-PPLEKTRA_FDROID_BUILD=true'),
            (['ci-variants.py', '--gradle-arg=-PPLEKTRA_FDROID_BUILD=false'], False, '-PPLEKTRA_FDROID_BUILD=false'),
        ):
            with self.subTest(argv=argv), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                write_generated(root, expect_fdroid)
                with patch.object(variants, 'ROOT', root), \
                        patch.object(variants.subprocess, 'run') as run, \
                        patch('sys.argv', argv):
                    variants.main()
                command = run.call_args[0][0]
                if expect_flag is None:
                    self.assertFalse(any('PLEKTRA_FDROID_BUILD' in arg for arg in command))
                else:
                    self.assertIn(expect_flag, command)


if __name__ == '__main__':
    unittest.main()
