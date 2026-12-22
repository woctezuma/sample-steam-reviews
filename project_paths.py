from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = PROJECT_ROOT / 'data'
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / 'output'
DEFAULT_MODEL_DIR = PROJECT_ROOT


def get_review_file_path(app_id, data_dir=None):
    directory = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    return directory / f'review_{app_id}.json'


def get_detected_languages_file_path(app_id, data_dir=None):
    directory = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    return directory / 'detected_languages' / f'{app_id}.json'


def get_output_file_path(app_id, output_dir=None):
    directory = Path(output_dir) if output_dir is not None else DEFAULT_OUTPUT_DIR
    return directory / f'{app_id}.txt'
