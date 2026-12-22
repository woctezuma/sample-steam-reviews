import argparse
import json
from pathlib import Path

from langdetect import DetectorFactory, detect, lang_detect_exception

from download_review_data import (
    get_artifact_app_id,
    get_top_100_app_ids,
    load_reviews,
    resolve_app_ids,
)
from project_paths import (
    DEFAULT_DATA_DIR,
    get_detected_languages_file_path,
)


def cluster_reviews_by_language(review_dict, verbose=False):
    reviews = review_dict['reviews']

    if verbose:
        print(f'#downloaded reviews = {len(reviews)}')

    languages = {}
    for review_id in reviews:
        language = reviews[review_id]['language']
        voted_up = reviews[review_id]['voted_up']

        if language not in languages:
            languages[language] = {True: [], False: []}
        languages[language][voted_up].append(review_id)

    return languages


def load_english_reviews(
    app_id=None,
    language_str='english',
    verbose=True,
    data_dir=None,
):
    review_dict = load_reviews(app_id, data_dir=data_dir)
    languages = cluster_reviews_by_language(review_dict)
    english_review_dict = {}

    for is_upvote in [True, False]:
        review_ids = languages.get(language_str, {}).get(is_upvote, [])
        for review_id in review_ids:
            review = review_dict['reviews'][review_id]
            english_review_dict[review_id] = {
                'review': review['review'],
                'voted_up': is_upvote,
                'weighted_vote_score': float(review['weighted_vote_score']),
            }

    if verbose:
        print(f'Loading {len(english_review_dict)} English reviews.')
    return english_review_dict


def get_positive_review_ids(english_review_dict):
    return filter(
        lambda x: english_review_dict[x]['voted_up'],
        english_review_dict.keys(),
    )


def get_negative_review_ids(english_review_dict):
    return filter(
        lambda x: not english_review_dict[x]['voted_up'],
        english_review_dict.keys(),
    )


def filter_out_short_reviews(english_review_dict, length_threshold=150):
    print(
        'Filtering out reviews with strictly fewer than {} characters.'.format(
            length_threshold,
        ),
    )
    return {
        review_id: review
        for review_id, review in english_review_dict.items()
        if len(review['review']) >= length_threshold
    }


def get_language_folder_name(data_dir=None):
    directory = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    language_folder = directory / 'detected_languages'
    language_folder.mkdir(parents=True, exist_ok=True)
    return language_folder


def get_language_file_name(app_id=None, data_dir=None):
    if app_id is None:
        app_id = get_artifact_app_id()

    language_file_name = get_detected_languages_file_path(app_id, data_dir)
    language_file_name.parent.mkdir(parents=True, exist_ok=True)
    return language_file_name


def detect_review_language(app_id=None, verbose=False, data_dir=None):
    english_review_dict = load_english_reviews(
        app_id,
        verbose=verbose,
        data_dir=data_dir,
    )
    output_file_name = get_language_file_name(app_id, data_dir)

    try:
        with output_file_name.open(encoding='utf8') as file:
            detected_languages = json.load(file)
    except FileNotFoundError:
        detected_languages = {}

    DetectorFactory.seed = 0
    is_new_review_processed = False

    for count, review_id in enumerate(english_review_dict):
        if verbose and (count + 1) % 1000 == 0:
            print(
                'Reviews processed by langdetect: {}/{}.'.format(
                    count + 1,
                    len(english_review_dict),
                ),
            )

        if review_id in detected_languages:
            continue

        review_content = english_review_dict[review_id]['review']
        is_new_review_processed = True
        try:
            detected_languages[review_id] = detect(review_content)
        except lang_detect_exception.LangDetectException:
            detected_languages[review_id] = 'unknown'
            print(review_content)

    if is_new_review_processed:
        with output_file_name.open('w', encoding='utf8') as file:
            json.dump(detected_languages, file)

    return detected_languages


def detect_review_language_for_top_100(verbose=True, data_dir=None):
    for app_id in get_top_100_app_ids():
        detect_review_language(app_id, verbose=verbose, data_dir=data_dir)


def apply_language_detector(data_dir=None, app_ids=None):
    if app_ids is None:
        app_ids = resolve_app_ids()
    for app_id in app_ids:
        detect_review_language(app_id, verbose=True, data_dir=data_dir)
    print('Done.\n')


def filter_out_reviews_not_detected_as_english(
    english_review_dict,
    detected_languages,
    expected_language_code='en',
):
    print(
        'Filtering out reviews which were not detected as {}.'.format(
            expected_language_code,
        ),
    )
    return {
        review_id: review
        for review_id, review in english_review_dict.items()
        if detected_languages.get(review_id) == expected_language_code
    }


def filter_reviews(
    app_id=None,
    data_dir=None,
    length_threshold=150,
    verbose=True,
):
    if app_id is None:
        app_id = get_artifact_app_id()

    english_review_dict = load_english_reviews(
        app_id,
        verbose=verbose,
        data_dir=data_dir,
    )
    english_review_dict = filter_out_short_reviews(
        english_review_dict,
        length_threshold=length_threshold,
    )
    print(f'#reviews = {len(english_review_dict)}')

    detected_languages = detect_review_language(
        app_id,
        verbose=verbose,
        data_dir=data_dir,
    )
    english_review_dict = filter_out_reviews_not_detected_as_english(
        english_review_dict,
        detected_languages,
    )
    print(f'#reviews = {len(english_review_dict)}')
    return english_review_dict


def build_argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--app-id',
        dest='app_ids',
        type=int,
        action='append',
        help='Steam app ID to filter; repeat for multiple games.',
    )
    parser.add_argument(
        '--include-top-100',
        action='store_true',
        help='Also filter reviews for the current top 100 games.',
    )
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument('--length-threshold', type=int, default=150)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)

    if args.app_ids is None and not args.include_top_100:
        apply_language_detector(data_dir=args.data_dir)
        filter_reviews(
            get_artifact_app_id(),
            data_dir=args.data_dir,
            length_threshold=args.length_threshold,
        )
        return

    app_ids = resolve_app_ids(args.app_ids, args.include_top_100)
    for app_id in app_ids:
        filter_reviews(
            app_id,
            data_dir=args.data_dir,
            length_threshold=args.length_threshold,
        )


if __name__ == '__main__':
    main()
