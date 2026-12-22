import argparse
from pathlib import Path

from download_review_data import get_artifact_app_id, resolve_app_ids
from filter_review_data import filter_reviews
from project_paths import DEFAULT_DATA_DIR, DEFAULT_OUTPUT_DIR, get_output_file_path
from sort_review_data import get_useful_review_ids


def concatenate_reviews_as_a_large_text(english_review_dict, separator='\n'):
    useful_positive_review_ids = get_useful_review_ids(
        english_review_dict,
        voted_up=True,
    )
    useful_negative_review_ids = get_useful_review_ids(
        english_review_dict,
        voted_up=False,
    )
    sorted_review_ids = useful_positive_review_ids + useful_negative_review_ids
    review_list = [
        english_review_dict[review_id]['review'] for review_id in sorted_review_ids
    ]
    return separator.join(review_list)


def get_output_folder_name(output_dir=None):
    directory = Path(output_dir) if output_dir is not None else DEFAULT_OUTPUT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def get_output_file_name(app_id=None, output_dir=None):
    if app_id is None:
        app_id = get_artifact_app_id()

    output_path = get_output_file_path(app_id, output_dir)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return output_path


def export_reviews(
    app_id=None,
    data_dir=None,
    output_dir=None,
    length_threshold=150,
):
    english_review_dict = filter_reviews(
        app_id,
        data_dir=data_dir,
        length_threshold=length_threshold,
    )
    concatenated_reviews = concatenate_reviews_as_a_large_text(english_review_dict)
    output_path = get_output_file_name(app_id, output_dir)
    with output_path.open('w', encoding='utf-8') as file:
        print(concatenated_reviews, file=file)
    return output_path


def build_argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--app-id',
        dest='app_ids',
        type=int,
        action='append',
        help='Steam app ID to export; repeat for multiple games.',
    )
    parser.add_argument(
        '--include-top-100',
        action='store_true',
        help='Also export reviews for the current top 100 games.',
    )
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument('--length-threshold', type=int, default=150)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    app_ids = resolve_app_ids(args.app_ids, args.include_top_100)
    for app_id in app_ids:
        export_reviews(
            app_id,
            data_dir=args.data_dir,
            output_dir=args.output_dir,
            length_threshold=args.length_threshold,
        )


if __name__ == '__main__':
    main()
