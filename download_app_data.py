import argparse
from pathlib import Path

import steampi.api

from download_review_data import (
    configure_data_dir,
    get_artifact_app_id,
    get_top_100_app_ids,
    resolve_app_ids,
)
from project_paths import DEFAULT_DATA_DIR


def download_app_details(app_id=None, data_dir=None):
    if app_id is None:
        app_id = get_artifact_app_id()

    configure_data_dir(data_dir)
    app_details, _, _ = steampi.api.load_app_details(str(app_id))
    return app_details


def download_app_details_for_top_100(data_dir=None):
    configure_data_dir(data_dir)
    for app_id in get_top_100_app_ids():
        download_app_details(app_id, data_dir=data_dir)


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
        help='Also download details for the current top 100 games.',
    )
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    app_ids = resolve_app_ids(args.app_ids, args.include_top_100)
    for app_id in app_ids:
        download_app_details(app_id, data_dir=args.data_dir)


if __name__ == '__main__':
    main()
