import argparse
import string
from collections import Counter, defaultdict
from pathlib import Path
from random import random

from download_review_data import get_artifact_app_id
from export_review_data import get_output_file_name
from project_paths import DEFAULT_OUTPUT_DIR


def train_char_lm(fname, order=4):
    with open(fname, encoding='utf-8') as file:
        data = file.read()
    lm = defaultdict(Counter)
    pad = '~' * order
    data = pad + data
    for i in range(len(data) - order):
        history, char = data[i : i + order], data[i + order]
        lm[history][char] += 1

    def normalize(counter):
        total = float(sum(counter.values()))
        return [(char, count / total) for char, count in counter.items()]

    return {history: normalize(chars) for history, chars in lm.items()}


def generate_letter(lm, history, order):
    history = history[-order:]
    dist = lm[history]
    value = random()
    for char, probability in dist:
        value -= probability
        if value <= 0:
            return char
    return dist[-1][0]


def generate_text(lm, order, nletters=1000):
    history = '~' * order
    out = []
    for _ in range(nletters):
        char = generate_letter(lm, history, order)
        history = history[-order:] + char
        out.append(char)
    return ''.join(out)


def print_corpus_info(app_id=None, output_dir=None):
    fname = get_output_file_name(app_id, output_dir)
    with open(fname, encoding='utf-8') as file:
        data = file.read()

    print(f'Corpus size: {len(data)} characters (with punctuation).')
    translator = str.maketrans('', '', string.punctuation)
    data = data.translate(translator)
    print(f'Corpus size: {len(data)} characters (without punctuation).')


def build_argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-id', type=int, default=get_artifact_app_id())
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument('--order', type=int, default=20)
    parser.add_argument('--num-letters', type=int, default=1000)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    fname = get_output_file_name(args.app_id, args.output_dir)
    print_corpus_info(args.app_id, args.output_dir)
    lm = train_char_lm(fname, order=args.order)
    print(generate_text(lm, args.order, nletters=args.num_letters))


if __name__ == '__main__':
    main()
