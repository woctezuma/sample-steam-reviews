import argparse
import json
import os
import time
from pathlib import Path

import steamreviews
import steamreviews.download_reviews as review_downloader
import steamspypi
import steampi.json_utils

from project_paths import DEFAULT_DATA_DIR, get_review_file_path


def get_artifact_app_id():
    return 583950


def get_top_100_app_ids():
    data = steamspypi.download({'request': 'top100in2weeks'})
    return list(data.keys())


def configure_data_dir(data_dir=None):
    directory = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    directory = directory.expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    data_path = str(directory) + os.sep

    def get_data_path():
        return data_path

    def get_processed_app_ids_filename(filename_root='idprocessed'):
        filename = f'{filename_root}_on_{time.strftime("%Y%m%d")}.txt'
        return str(directory / filename)

    review_downloader.get_data_path = get_data_path
    review_downloader.get_processed_app_ids_filename = (
        get_processed_app_ids_filename
    )
    steampi.json_utils.get_data_path = get_data_path
    return directory


def download_reviews(app_id=None, data_dir=None):
    if app_id is None:
        app_id = get_artifact_app_id()

    configure_data_dir(data_dir)
    review_dict, _ = steamreviews.download_reviews_for_app_id(app_id)
    return review_dict


def dowload_reviews(app_id=None, data_dir=None):
    return download_reviews(app_id, data_dir)


def load_reviews(app_id=None, data_dir=None):
    if app_id is None:
        app_id = get_artifact_app_id()

    try:
        with get_review_file_path(app_id, data_dir).open(encoding='utf8') as file:
            review_dict = json.load(file)
    except FileNotFoundError:
        review_dict = {
            'reviews': {},
            'query_summary': {'total_reviews': -1},
        }

    if 'cursors' not in review_dict:
        review_dict['cursors'] = {}
    return review_dict


def download_reviews_for_top_100(data_dir=None):
    configure_data_dir(data_dir)
    app_ids = get_top_100_app_ids()
    request_params = {
        'language': 'english',
        'filter': 'recent',
        'day_range': '28',
    }
    steamreviews.download_reviews_for_app_id_batch(
        app_ids,
        chosen_request_params=request_params,
    )


def resolve_app_ids(app_ids=None, include_top_100=False):
    use_default = app_ids is None
    resolved = list(app_ids) if not use_default else [get_artifact_app_id()]
    if use_default or include_top_100:
        resolved.extend(get_top_100_app_ids())
    return list(dict.fromkeys(resolved))


def build_argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--app-id',
        dest='app_ids',
        type=int,
        action='append',
        help='Steam app ID to download; repeat for multiple games.',
    )
    parser.add_argument(
        '--include-top-100',
        action='store_true',
        help='Also download recent reviews for the current top 100 games.',
    )
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    app_ids = args.app_ids if args.app_ids is not None else [get_artifact_app_id()]

    for app_id in dict.fromkeys(app_ids):
        download_reviews(app_id, data_dir=args.data_dir)

    if args.app_ids is None or args.include_top_100:
        download_reviews_for_top_100(data_dir=args.data_dir)


if __name__ == '__main__':
    main()
