# References:
# -   Text classification: https://github.com/keras-team/keras/blob/master/examples/pretrained_word_embeddings.py
# -   Text generation: https://gist.github.com/maxim5/c35ef2238ae708ccb0e55624e9e0252b
# -   GloVe embeddings withing spaCy: https://spacy.io/models/en#section-en_vectors_web_lg
# -   GloVe embeddings: https://nlp.stanford.edu/projects/glove/

import argparse
import string
from pathlib import Path

import numpy as np
import spacy
from keras.callbacks import LambdaCallback, ModelCheckpoint
from keras.initializers import Constant
from keras.layers import Dense, Dropout, Embedding, Input, LSTM
from keras.models import Sequential, load_model

from download_review_data import get_artifact_app_id
from export_review_data import get_output_file_name
from project_paths import DEFAULT_MODEL_DIR, DEFAULT_OUTPUT_DIR


def chunks(items, n, overlap_size=0):
    # Reference: https://stackoverflow.com/a/36586925/
    # Reference: https://stackoverflow.com/a/312464
    """Yield successive n-sized chunks from items."""
    for i in range(0, len(items), n - overlap_size):
        yield items[i : i + n]


def sample(preds, temperature=1.0):
    if temperature <= 0:
        return np.argmax(preds)
    preds = np.asarray(preds).astype('float64')
    preds = np.log(preds) / temperature
    exp_preds = np.exp(preds)
    preds = exp_preds / np.sum(exp_preds)
    probas = np.random.multinomial(1, preds, 1)
    return np.argmax(probas)


def tokenize(doc, word_model=None):
    if word_model is None:
        nlp = spacy.load('en_vectors_web_lg')
        word_model = nlp.vocab

    translator = str.maketrans('', '', string.punctuation)
    tokens = [
        word
        for word in doc.lower().translate(translator).split()
        if word_model.has_vector(word)
    ]
    return tokens


def filter_sentences(
    tokens,
    max_sentence_len,
    overlap_size,
    filter_min=True,
    filter_max=True,
):
    current_sentences = list(chunks(tokens, max_sentence_len, overlap_size))
    if filter_min:
        # At least, two words, so that we can predict the last one based on the previous one(s).
        current_sentences = [
            sentence for sentence in current_sentences if len(sentence) > 1
        ]
    if filter_max:
        # Exactly the number of words expected
        current_sentences = [
            sentence
            for sentence in current_sentences
            if len(sentence) == max_sentence_len
        ]
    return current_sentences


def train_model(
    path,
    max_sentence_len=40,
    overlap_size=0,
    num_epochs=20,
    full_model_filename=None,
    initial_epoch=0,
    filter_max=True,
    model_dir=None,
):
    model_dir = Path(model_dir) if model_dir is not None else DEFAULT_MODEL_DIR
    model_dir.mkdir(parents=True, exist_ok=True)
    if overlap_size is None:
        overlap_size = max_sentence_len - 1

    assert 0 <= overlap_size < max_sentence_len

    print('\nLoading GloVe...')
    nlp = spacy.load('en_vectors_web_lg')
    word_model = nlp.vocab

    print('\nPreparing the sentences...')

    data_driven_vocabulary = set()

    with open(path, encoding='utf-8') as f:
        docs = f.readlines()
    sentences = []
    for doc in docs:
        tokens = tokenize(doc, word_model)
        current_sentences = filter_sentences(
            tokens,
            max_sentence_len,
            overlap_size,
            filter_max=filter_max,
        )
        sentences.extend(current_sentences)

        data_driven_vocabulary = data_driven_vocabulary.union(tokens)

    num_unique_words = len(data_driven_vocabulary)

    print(f'Num sentences: {len(sentences)}')
    print(f'Num unique words: {num_unique_words}')

    # Work on the full GloVe matrix

    true_pretrained_weights = word_model.vectors.data

    num_word_features = true_pretrained_weights.shape[1]

    def true_word2idx(my_word):
        my_key = word_model.strings[my_word]
        return word_model.vectors.find(key=my_key)

    def true_idx2word(my_row):
        my_key = list(word_model.vectors.keys())[my_row]
        my_word = word_model.strings[my_key]
        return my_word

    # Trim the GloVe matrix to lower RAM usage

    sorted_data_driven_vocabulary = sorted(list(data_driven_vocabulary))

    word_indices = {c: i for i, c in enumerate(sorted_data_driven_vocabulary)}
    indices_word = {i: c for i, c in enumerate(sorted_data_driven_vocabulary)}

    def word2idx(my_word):
        return word_indices.get(my_word, None)

    def idx2word(my_row):
        return indices_word[my_row]

    pretrained_weights = np.zeros((num_unique_words, num_word_features))
    for my_row in range(num_unique_words):
        true_row = true_word2idx(idx2word(my_row))
        pretrained_weights[my_row] = true_pretrained_weights[true_row, :]

    vocab_size, emdedding_size = pretrained_weights.shape
    print('Result embedding shape:', pretrained_weights.shape)

    print('\nPreparing the data for LSTM...')
    train_x = np.zeros([len(sentences), max_sentence_len], dtype=np.int32)
    train_y = np.zeros([len(sentences)], dtype=np.int32)
    for i, sentence in enumerate(sentences):
        for t, word in enumerate(sentence[:-1]):
            train_x[i, t] = word2idx(word)
            train_y[i] = word2idx(sentence[-1])
    print('train_x shape:', train_x.shape)
    print('train_y shape:', train_y.shape)

    print('\nTraining LSTM...')
    model = Sequential()
    model.add(Input(shape=(None,), dtype='int32'))
    model.add(
        Embedding(
            input_dim=vocab_size,
            output_dim=emdedding_size,
            embeddings_initializer=Constant(pretrained_weights),
            trainable=False,
        ),
    )
    model.add(LSTM(512, return_sequences=True))
    model.add(Dropout(0.5))
    model.add(LSTM(512, return_sequences=False))
    model.add(Dropout(0.5))
    model.add(Dense(units=vocab_size, activation='softmax'))
    model.compile(loss='sparse_categorical_crossentropy', optimizer='adam')

    def on_epoch_end(epoch, _):
        print('\nGenerating text after epoch: %d' % epoch)
        generate_examples(model, sorted_data_driven_vocabulary, word_model)

    print_callback = LambdaCallback(on_epoch_end=on_epoch_end)

    save_callback = ModelCheckpoint(
        filepath=str(
            model_dir / 'model.word_level_rnn_with_embeddings.epoch_{epoch:02d}.keras',
        ),
        save_weights_only=False,
    )

    if full_model_filename is not None:
        try:
            print(
                'Loading model {} with initial epoch = {}'.format(
                    full_model_filename,
                    initial_epoch,
                ),
            )
            model = load_model(full_model_filename)
        except FileNotFoundError:
            print('Model not found. Setting initial epoch to 0.')
            initial_epoch = 0

    model.fit(
        train_x,
        train_y,
        batch_size=128,
        epochs=num_epochs,
        initial_epoch=initial_epoch,
        callbacks=[print_callback, save_callback],
    )

    return model, sorted_data_driven_vocabulary


def get_examples_of_sentence_start():
    texts = [
        'i like this game because',
        'i do not like this game because',
        'the',
        'a',
        'Sadly, randomness affects the most important aspects of gameplay. '
        'From a competitive standpoint, this game feels very much like Gwent '
        'in how alot it is a game of math. If you really want to play a card '
        'game, look for',
    ]

    return texts


def generic_generate_next(
    sentence,
    model,
    sorted_data_driven_vocabulary,
    word_model=None,
    num_generated=10,
):
    word_indices = {c: i for i, c in enumerate(sorted_data_driven_vocabulary)}
    indices_word = {i: c for i, c in enumerate(sorted_data_driven_vocabulary)}

    tokens = tokenize(sentence, word_model)
    word_idxs = [word_indices[word] for word in tokens]
    for _i in range(num_generated):
        prediction = model.predict(x=np.array([word_idxs]), verbose=0)[0]
        idx = sample(prediction[-1], temperature=0.7)
        word_idxs.append(idx)

    generated_text = ' '.join(indices_word[idx] for idx in word_idxs)

    return generated_text


def generate_examples(
    model,
    sorted_data_driven_vocabulary,
    word_model=None,
    num_generated=10,
):
    for text in get_examples_of_sentence_start():
        my_sample = generic_generate_next(
            text,
            model,
            sorted_data_driven_vocabulary,
            word_model,
            num_generated,
        )
        print(f'{text}...\n-> {my_sample}')
    return


def get_vocabulary_file_name(model_dir=None):
    directory = Path(model_dir) if model_dir is not None else DEFAULT_MODEL_DIR
    return directory / 'vocabulary.word_level_rnn_with_embeddings.txt'


def build_argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-id', type=int, default=get_artifact_app_id())
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument('--model-dir', type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument('--initial-model', type=Path)
    parser.add_argument('--epochs', type=int, default=20)
    parser.add_argument('--max-sentence-len', type=int, default=40)
    parser.add_argument('--overlap-size', type=int, default=35)
    parser.add_argument('--keep-partial-sentences', action='store_true')
    parser.add_argument('--skip-generation', action='store_true')
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    text_file_name = get_output_file_name(args.app_id, args.output_dir)
    model, sorted_data_driven_vocabulary = train_model(
        path=text_file_name,
        max_sentence_len=args.max_sentence_len,
        overlap_size=args.overlap_size,
        num_epochs=args.epochs,
        full_model_filename=args.initial_model,
        filter_max=not args.keep_partial_sentences,
        model_dir=args.model_dir,
    )

    vocabulary_path = get_vocabulary_file_name(args.model_dir)
    vocabulary_path.write_text(
        repr(sorted_data_driven_vocabulary) + '\n',
        encoding='utf-8',
    )

    if not args.skip_generation:
        nlp = spacy.load('en_vectors_web_lg')
        generate_examples(
            model,
            sorted_data_driven_vocabulary,
            nlp.vocab,
            num_generated=10,
        )


if __name__ == '__main__':
    main()
