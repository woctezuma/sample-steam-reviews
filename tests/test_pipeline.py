import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import steampi.json_utils
import steamreviews.download_reviews as review_downloader

import download_app_data
import download_review_data
import export_review_data
import filter_review_data
from char_level_ngrams import generate_text, train_char_lm
from download_review_data import (
    configure_data_dir,
    download_reviews,
    get_artifact_app_id,
    load_reviews,
)
from export_review_data import (
    concatenate_reviews_as_a_large_text,
    export_reviews,
)
from filter_review_data import (
    cluster_reviews_by_language,
    detect_review_language,
    filter_out_reviews_not_detected_as_english,
    filter_out_short_reviews,
    filter_reviews,
    load_english_reviews,
)
from project_paths import DEFAULT_DATA_DIR, DEFAULT_OUTPUT_DIR
from sort_review_data import get_useful_review_ids

FIXTURE_DIR = Path(__file__).parent / 'fixtures'
APP_ID = 42


def load_fixture():
    return json.loads((FIXTURE_DIR / f'review_{APP_ID}.json').read_text())


def make_english_reviews():
    return {
        '1': {
            'review': 'positive low',
            'voted_up': True,
            'weighted_vote_score': 0.2,
        },
        '2': {
            'review': 'negative high',
            'voted_up': False,
            'weighted_vote_score': 0.9,
        },
        '3': {
            'review': 'positive high',
            'voted_up': True,
            'weighted_vote_score': 0.8,
        },
        '4': {
            'review': 'negative low',
            'voted_up': False,
            'weighted_vote_score': 0.1,
        },
    }


class TemporaryDirectoryTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.data_dir = self.root / 'data'
        self.output_dir = self.root / 'output'
        self.data_dir.mkdir()


class DownloadReviewDataTests(TemporaryDirectoryTestCase):
    def test_load_reviews_uses_configured_data_dir(self):
        fixture_path = self.data_dir / f'review_{APP_ID}.json'
        fixture_path.write_text((FIXTURE_DIR / fixture_path.name).read_text())

        with patch(
            'download_review_data.steamreviews.load_review_dict',
        ) as library_load:
            review_dict = load_reviews(APP_ID, data_dir=self.data_dir)

        library_load.assert_not_called()
        self.assertEqual(review_dict['query_summary']['total_reviews'], 3)
        self.assertEqual(set(review_dict['reviews']), {'1', '2', '3'})

    def test_load_missing_reviews_returns_empty_dict(self):
        review_dict = load_reviews(APP_ID, data_dir=self.data_dir)
        self.assertEqual(review_dict['reviews'], {})
        self.assertEqual(review_dict['query_summary']['total_reviews'], -1)
        self.assertEqual(review_dict['cursors'], {})

    def test_configure_data_dir_updates_steam_library_paths(self):
        with (
            patch.object(review_downloader, 'get_data_path'),
            patch.object(review_downloader, 'get_processed_app_ids_filename'),
            patch.object(steampi.json_utils, 'get_data_path'),
        ):
            configured = configure_data_dir(self.data_dir)
            processed_path = Path(
                review_downloader.get_processed_app_ids_filename(),
            )

            self.assertEqual(configured, self.data_dir.resolve())
            self.assertEqual(
                Path(review_downloader.get_data_path()),
                self.data_dir.resolve(),
            )
            self.assertEqual(processed_path.parent, self.data_dir.resolve())
            self.assertEqual(
                Path(steampi.json_utils.get_data_path()),
                self.data_dir.resolve(),
            )

    def test_download_reviews_passes_app_id_and_data_dir(self):
        expected = {'reviews': {}}
        with (
            patch.object(
                download_review_data,
                'configure_data_dir',
            ) as configure,
            patch.object(
                download_review_data.steamreviews,
                'download_reviews_for_app_id',
                return_value=(expected, 0),
            ) as download,
        ):
            result = download_reviews(APP_ID, data_dir=self.data_dir)

        self.assertIs(result, expected)
        configure.assert_called_once_with(self.data_dir)
        download.assert_called_once_with(APP_ID)

    def test_main_with_explicit_app_ids_skips_top_100(self):
        with (
            patch.object(download_review_data, 'download_reviews') as download,
            patch.object(
                download_review_data,
                'download_reviews_for_top_100',
            ) as top_100,
        ):
            download_review_data.main(
                [
                    '--app-id',
                    '42',
                    '--app-id',
                    '7',
                    '--data-dir',
                    str(self.data_dir),
                ],
            )

        self.assertEqual(
            download.call_args_list,
            [
                call(42, data_dir=self.data_dir),
                call(7, data_dir=self.data_dir),
            ],
        )
        top_100.assert_not_called()

    def test_default_main_preserves_top_100_download(self):
        with (
            patch.object(download_review_data, 'download_reviews') as download,
            patch.object(
                download_review_data,
                'download_reviews_for_top_100',
            ) as top_100,
        ):
            download_review_data.main(['--data-dir', str(self.data_dir)])

        download.assert_called_once_with(
            get_artifact_app_id(),
            data_dir=self.data_dir,
        )
        top_100.assert_called_once_with(data_dir=self.data_dir)

    def test_download_app_details_mocks_steam_api(self):
        expected = {'name': 'Example Game'}
        with (
            patch.object(download_app_data, 'configure_data_dir') as configure,
            patch.object(
                download_app_data.steampi.api,
                'load_app_details',
                return_value=(expected, True, 200),
            ) as load_details,
        ):
            result = download_app_data.download_app_details(
                APP_ID,
                data_dir=self.data_dir,
            )

        self.assertIs(result, expected)
        configure.assert_called_once_with(self.data_dir)
        load_details.assert_called_once_with(str(APP_ID))


class FilterReviewDataTests(TemporaryDirectoryTestCase):
    def test_cluster_reviews_by_language_and_vote(self):
        languages = cluster_reviews_by_language(load_fixture())
        self.assertEqual(languages['english'][True], ['1'])
        self.assertEqual(languages['english'][False], ['2'])
        self.assertEqual(languages['french'][True], ['3'])

    def test_load_english_reviews_excludes_other_languages(self):
        with patch.object(
            filter_review_data,
            'load_reviews',
            return_value=load_fixture(),
        ) as load:
            reviews = load_english_reviews(
                APP_ID,
                verbose=False,
                data_dir=self.data_dir,
            )

        load.assert_called_once_with(APP_ID, data_dir=self.data_dir)
        self.assertEqual(set(reviews), {'1', '2'})
        self.assertIsInstance(reviews['1']['weighted_vote_score'], float)
        self.assertFalse(reviews['2']['voted_up'])

    def test_short_review_filter_uses_configurable_threshold(self):
        reviews = make_english_reviews()
        filtered = filter_out_short_reviews(reviews, length_threshold=13)
        self.assertEqual(set(filtered), {'2', '3'})

    def test_language_filter_skips_missing_detections(self):
        reviews = make_english_reviews()
        filtered = filter_out_reviews_not_detected_as_english(
            reviews,
            {'1': 'en', '2': 'fr', '3': 'en'},
        )
        self.assertEqual(set(filtered), {'1', '3'})

    def test_language_detection_is_cached_in_data_dir(self):
        reviews = {
            '1': {'review': 'An English review.'},
            '2': {'review': 'Une critique française.'},
        }
        with (
            patch.object(
                filter_review_data,
                'load_english_reviews',
                return_value=reviews,
            ),
            patch.object(
                filter_review_data,
                'detect',
                side_effect=['en', 'fr'],
            ) as detector,
        ):
            first = detect_review_language(APP_ID, data_dir=self.data_dir)
            second = detect_review_language(APP_ID, data_dir=self.data_dir)

        self.assertEqual(first, {'1': 'en', '2': 'fr'})
        self.assertEqual(second, first)
        self.assertEqual(detector.call_count, 2)
        cache_path = self.data_dir / 'detected_languages' / f'{APP_ID}.json'
        self.assertEqual(json.loads(cache_path.read_text()), first)

    def test_filter_reviews_combines_length_and_language_filters(self):
        reviews = make_english_reviews()
        with (
            patch.object(
                filter_review_data,
                'load_english_reviews',
                return_value=reviews,
            ),
            patch.object(
                filter_review_data,
                'detect_review_language',
                return_value={'1': 'en', '2': 'en', '3': 'en', '4': 'en'},
            ),
        ):
            filtered = filter_reviews(
                APP_ID,
                data_dir=self.data_dir,
                length_threshold=13,
                verbose=False,
            )

        self.assertEqual(set(filtered), {'2', '3'})


class ExportReviewDataTests(TemporaryDirectoryTestCase):
    def test_useful_review_ids_are_sorted_by_score_and_vote(self):
        reviews = make_english_reviews()
        self.assertEqual(get_useful_review_ids(reviews, True), ['3', '1'])
        self.assertEqual(get_useful_review_ids(reviews, False), ['2', '4'])
        self.assertEqual(get_useful_review_ids(reviews), ['2', '3', '1', '4'])

    def test_concatenate_reviews_groups_positive_then_negative(self):
        text = concatenate_reviews_as_a_large_text(make_english_reviews())
        self.assertEqual(
            text,
            'positive high\npositive low\nnegative high\nnegative low',
        )

    def test_export_reviews_writes_to_configured_output_dir(self):
        with patch.object(
            export_review_data,
            'filter_reviews',
            return_value=make_english_reviews(),
        ) as filter_mock:
            output_path = export_reviews(
                APP_ID,
                data_dir=self.data_dir,
                output_dir=self.output_dir,
                length_threshold=99,
            )

        self.assertEqual(output_path, self.output_dir / f'{APP_ID}.txt')
        self.assertEqual(
            output_path.read_text(),
            'positive high\npositive low\nnegative high\nnegative low\n',
        )
        filter_mock.assert_called_once_with(
            APP_ID,
            data_dir=self.data_dir,
            length_threshold=99,
        )

    def test_default_paths_are_absolute(self):
        self.assertTrue(DEFAULT_DATA_DIR.is_absolute())
        self.assertTrue(DEFAULT_OUTPUT_DIR.is_absolute())


class CharLevelNGramTests(TemporaryDirectoryTestCase):
    def test_train_and_generate_from_temporary_corpus(self):
        corpus_path = self.root / 'corpus.txt'
        corpus_path.write_text('ab' * 20)
        model = train_char_lm(corpus_path, order=1)
        generated = generate_text(model, order=1, nletters=20)
        self.assertEqual(len(generated), 20)
        self.assertEqual(set(generated), {'a', 'b'})


if __name__ == '__main__':
    unittest.main()
