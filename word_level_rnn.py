import argparse
import random
from pathlib import Path

import numpy as np
from keras.layers import LSTM, Dense, Dropout, Input
from keras.models import Sequential, model_from_json

from download_review_data import get_artifact_app_id
from export_review_data import get_output_file_name
from project_paths import DEFAULT_MODEL_DIR, DEFAULT_OUTPUT_DIR


def get_model_architecture_file_name(model_dir=None):
    directory = Path(model_dir) if model_dir is not None else DEFAULT_MODEL_DIR
    return directory / 'word_level_rnn_model_architecture.json'


def get_model_weights_file_name(model_dir=None):
    directory = Path(model_dir) if model_dir is not None else DEFAULT_MODEL_DIR
    return directory / 'word_level_rnn_model_weights.weights.h5'


def sample(a, temperature=1.0):
    a = np.log(a) / temperature
    a = np.exp(a) / np.sum(np.exp(a))
    if sum(a) > 1.0:
        a *= 0.999
    return np.argmax(np.random.multinomial(1, a, 1))


def train(
    path,
    maxlen=30,
    model_dir=None,
    iterations=749,
    epochs_per_iteration=3,
):
    model_dir = Path(model_dir) if model_dir is not None else DEFAULT_MODEL_DIR
    model_dir.mkdir(parents=True, exist_ok=True)
    text = Path(path).read_text(encoding='utf-8').lower()
    print(f'corpus length: {len(text)}')

    chars = set(text)
    words = sorted(set(text.split()))
    print(f'total number of unique words: {len(words)}')
    print(f'total number of unique chars: {len(chars)}')

    word_indices = {word: i for i, word in enumerate(words)}
    step = 3
    print(f'maxlen: {maxlen} ; step: {step}')

    sentences = []
    next_words = []
    list_words = text.lower().split()
    for i in range(0, len(list_words) - maxlen, step):
        sentences.append(list_words[i : i + maxlen])
        next_words.append(list_words[i + maxlen])

    if not sentences:
        raise ValueError('The corpus must contain more words than maxlen.')

    print(f'length of sentence list: {len(sentences)}')
    print(f'length of next_word list: {len(next_words)}')
    print('Vectorization...')
    X = np.zeros((len(sentences), maxlen, len(words)), dtype=bool)
    y = np.zeros((len(sentences), len(words)), dtype=bool)
    for i, sentence in enumerate(sentences):
        for t, word in enumerate(sentence):
            X[i, t, word_indices[word]] = 1
        y[i, word_indices[next_words[i]]] = 1

    print('Building model...')
    model = Sequential()
    model.add(Input(shape=(maxlen, len(words))))
    model.add(LSTM(512, return_sequences=True))
    model.add(Dropout(0.5))
    model.add(LSTM(512, return_sequences=False))
    model.add(Dropout(0.5))
    model.add(Dense(len(words), activation='softmax'))
    model.compile(loss='categorical_crossentropy', optimizer='adam')

    weights_path = get_model_weights_file_name(model_dir)
    if weights_path.exists():
        model.load_weights(weights_path)

    architecture_path = get_model_architecture_file_name(model_dir)
    for iteration in range(1, iterations + 1):
        print(f'Iteration {iteration}')
        model.fit(X, y, batch_size=500, epochs=epochs_per_iteration)
        architecture_path.write_text(model.to_json(), encoding='utf-8')
        model.save_weights(weights_path, overwrite=True)

    return model


def generate_from_word_level_rnn(
    path,
    maxlen=30,
    diversity=1.0,
    min_sent_len=10,
    max_sent_len=65,
    model_dir=None,
):
    text = Path(path).read_text(encoding='utf-8').lower().split()[:4940]
    if len(text) <= maxlen:
        raise ValueError('The corpus must contain more words than maxlen.')

    words = sorted(set(text))
    start_index = random.randint(0, len(text) - maxlen - 1)
    word_indices = {word: i for i, word in enumerate(words)}
    indices_word = {i: word for i, word in enumerate(words)}
    model = load_model(model_dir)
    sentence = text[start_index : start_index + maxlen]
    response = []

    for _ in range(random.randint(min_sent_len, max_sent_len)):
        x = np.zeros((1, maxlen, len(words)))
        for t, word in enumerate(sentence):
            x[0, t, word_indices[word]] = 1.0
        preds = model.predict(x, verbose=0)[0]
        next_index = sample(preds, diversity)
        next_word = indices_word[next_index]
        if not response or response[-1] != next_word:
            response.append(next_word)
        sentence = sentence[1:] + [next_word]

    return ' '.join(response)


def load_model(model_dir=None):
    architecture_path = get_model_architecture_file_name(model_dir)
    model = model_from_json(architecture_path.read_text(encoding='utf-8'))
    model.load_weights(get_model_weights_file_name(model_dir))
    model.compile(loss='categorical_crossentropy', optimizer='rmsprop')
    return model


def build_argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-id', type=int, default=get_artifact_app_id())
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument('--model-dir', type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument('--maxlen', type=int, default=30)
    parser.add_argument('--iterations', type=int, default=749)
    parser.add_argument('--epochs-per-iteration', type=int, default=3)
    parser.add_argument('--skip-generation', action='store_true')
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    text_file_name = get_output_file_name(args.app_id, args.output_dir)
    train(
        path=text_file_name,
        maxlen=args.maxlen,
        model_dir=args.model_dir,
        iterations=args.iterations,
        epochs_per_iteration=args.epochs_per_iteration,
    )
    if not args.skip_generation:
        print(
            generate_from_word_level_rnn(
                path=text_file_name,
                maxlen=args.maxlen,
                model_dir=args.model_dir,
            ),
        )


if __name__ == '__main__':
    main()
