# Sample Steam Reviews

[![Build status](https://github.com/woctezuma/sample-steam-reviews/actions/workflows/python-package.yml/badge.svg)](https://github.com/woctezuma/sample-steam-reviews/actions/workflows/python-package.yml)
[![Code coverage](https://codecov.io/gh/woctezuma/sample-steam-reviews/branch/master/graph/badge.svg)](https://codecov.io/gh/woctezuma/sample-steam-reviews)
[![Code quality](https://api.codacy.com/project/badge/Grade/1f8b420b27344e48bfa54dee59d76f62)](https://www.codacy.com/app/woctezuma/sample-steam-reviews)

Python scripts and notebooks for sampling Steam reviews and experimenting with character- and word-level text generation. The default game is [Artifact](https://store.steampowered.com/app/583950/Artifact/) (app ID `583950`).

The original model outputs and experimental notes are in [the results document](docs/results.md).

## Requirements

- Python 3.12 or newer.
- A virtual environment is recommended.
- Downloading reviews and app details requires network access to Steam.

Install the lightweight data-pipeline dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Install the optional training dependencies only when running the neural-network scripts:

```bash
python -m pip install -r requirements-ml.txt
```

The embeddings trainer also requires spaCy's separate vectors model:

```bash
python -m spacy download en_vectors_web_lg
```

## Quickstart

These commands process only Artifact. Explicit `--app-id` values avoid the legacy no-argument top-100 behavior.

```bash
python download_review_data.py --app-id 583950
python filter_review_data.py --app-id 583950 --length-threshold 150
python export_review_data.py --app-id 583950
python display_review_data.py --app-id 583950
python sort_review_data.py --app-id 583950
```

Download store descriptions separately when needed:

```bash
python download_app_data.py --app-id 583950
```

### Select games and locations

- Repeat `--app-id` to process multiple games, for example `--app-id 583950 --app-id 440`.
- Use `--include-top-100` with the download, filter, or export scripts to add the current top 100 games.
- Use `--data-dir` to override the input/cache directory.
- Use `--output-dir` to override the exported-text directory.
- Run any script with `--help` for all options and its default behavior.

Without explicit app IDs, the download and export scripts retain their original behavior of processing Artifact and the current top 100 games. Downloading all reviews can make many Steam API calls and take a long time.

### Files

Defaults are resolved relative to the repository, so commands also work from another working directory.

| Artifact | Default location |
| --- | --- |
| Downloaded reviews | `data/review_<app_id>.json` |
| App details | `data/appdetails/appID_<app_id>.json` |
| Detected-language cache | `data/detected_languages/<app_id>.json` |
| Exported review corpus | `output/<app_id>.txt` |
| Model checkpoints | Repository root, or `--model-dir` |

## Model training

Install `requirements-ml.txt` before running these commands. LSTM training on the full corpus is computationally intensive and can require substantial RAM; start with small epoch and iteration counts.

```bash
python char_level_ngrams.py --app-id 583950 --order 20 --num-letters 1000

python char_level_rnn.py \
  --app-id 583950 \
  --epochs 20 \
  --model-dir output/models

python word_level_rnn.py \
  --app-id 583950 \
  --iterations 10 \
  --epochs-per-iteration 1 \
  --model-dir output/models

python word_level_rnn_with_embeddings.py \
  --app-id 583950 \
  --epochs 20 \
  --model-dir output/models
```

Use `--skip-generation` with the neural-network trainers to train without generating samples afterward. Checkpoints use the current Keras `.keras` or `.weights.h5` formats.

### Notebooks

The original notebooks remain available as historical experiments and can have additional package requirements:

- [Character-level RNN](https://colab.research.google.com/github/woctezuma/sample-steam-reviews/blob/master/char_level_rnn.ipynb)
- [Word-level RNN](https://colab.research.google.com/github/woctezuma/sample-steam-reviews/blob/master/word_level_rnn.ipynb)
- [Word-level RNN with embeddings](https://colab.research.google.com/github/woctezuma/sample-steam-reviews/blob/master/word_level_rnn_with_embeddings.ipynb)
- [textgenrnn](https://colab.research.google.com/github/woctezuma/sample-steam-reviews/blob/master/textgenrnn.ipynb)
- [GPT-2](https://colab.research.google.com/github/woctezuma/sample-steam-reviews/blob/master/gpt_2.ipynb)

## Tests

The test suite uses local fixtures and mocks Steam API calls; it does not download reviews or train models.

```bash
python -m pip install flake8 pytest pytest-cov
pytest
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
```

CI runs the data-pipeline tests on Python 3.12, 3.13, and 3.14, plus a separate TensorFlow/Keras import and CLI smoke job.

## License

See [LICENSE](LICENSE).
