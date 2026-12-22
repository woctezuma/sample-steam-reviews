import argparse
from pathlib import Path

from download_review_data import get_artifact_app_id
from filter_review_data import (
    get_negative_review_ids,
    get_positive_review_ids,
    load_english_reviews,
)
from project_paths import DEFAULT_DATA_DIR


def get_useful_review_ids(english_review_dict, voted_up=None):
    if voted_up is None:
        review_ids = english_review_dict.keys()
    elif voted_up:
        review_ids = get_positive_review_ids(english_review_dict)
    else:
        review_ids = get_negative_review_ids(english_review_dict)

    return sorted(
        review_ids,
        key=lambda x: english_review_dict[x]['weighted_vote_score'],
        reverse=True,
    )


def print_useful_reviews(english_review_dict, verbose=True):
    useful_positive_review_ids = get_useful_review_ids(
        english_review_dict,
        voted_up=True,
    )
    useful_negative_review_ids = get_useful_review_ids(
        english_review_dict,
        voted_up=False,
    )
    the_most_useful_positive_review = english_review_dict[
        useful_positive_review_ids[0]
    ]['review']
    the_most_useful_negative_review = english_review_dict[
        useful_negative_review_ids[0]
    ]['review']

    print(
        'The most useful positive review: {} characters'.format(
            len(the_most_useful_positive_review),
        ),
    )
    print(
        'The most useful negative review: {} characters'.format(
            len(the_most_useful_negative_review),
        ),
    )

    if verbose:
        print('\n[POSITIVE]\n----------\n')
        print(the_most_useful_positive_review)
        print('\n[NEGATIVE]\n----------\n')
        print(the_most_useful_negative_review)


def build_argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-id', type=int, default=get_artifact_app_id())
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    english_review_dict = load_english_reviews(
        args.app_id,
        data_dir=args.data_dir,
    )
    print_useful_reviews(english_review_dict)


if __name__ == '__main__':
    main()
