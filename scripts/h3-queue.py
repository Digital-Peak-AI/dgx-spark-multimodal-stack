"""Single-owner FastH3 worker. Use trusted local YAML files only."""
import argparse
from copy import deepcopy
from pathlib import Path
import re
import time

import yaml

BASE = Path('configs/h3/ref2va.yaml')
QUEUE = Path('queue')


def read_yaml(path):
    return yaml.safe_load(path.read_text(encoding='utf-8'))


def validate(path):
    """Allow only content, seed, orientation and filename changes to this recipe."""
    if path.is_symlink() or not re.fullmatch(r'[A-Za-z0-9_-]+\.yaml', path.name):
        raise ValueError('Use a regular job file with a simple name')
    job = read_yaml(path)
    expected = read_yaml(BASE)
    request = job['request']
    sample = request['sampling']
    if not isinstance(request['prompt'], str) or not request['prompt'].strip():
        raise ValueError('Supply a prompt')
    if type(sample['seed']) is not int or sample['seed'] < 0:
        raise ValueError('Use a nonnegative integer seed')
    if (sample['width'], sample['height']) not in [(480, 832), (832, 480)]:
        raise ValueError('Use 480x832 or 832x480')
    template = expected['request']
    template['prompt'] = request['prompt']
    for key in ('seed', 'width', 'height'):
        template['sampling'][key] = sample[key]
    for ref, original in zip(request['inputs']['references'],
                             template['inputs']['references'], strict=True):
        source = Path(ref['source'])
        if source.parent != Path('inputs') or source.is_symlink() or not source.is_file():
            raise ValueError('Place both local references directly under inputs/')
        original['source'] = source.as_posix()
    output = Path('outputs') / (path.stem + '.mp4')
    template['output']['output_path'] = output.as_posix()
    if job != expected:
        raise ValueError('Keep the reference profile and use outputs/<job-name>.mp4')
    if output.exists() or output.is_symlink() or (QUEUE / 'done' / path.name).exists():
        raise ValueError('This job name has been used. Choose a new name.')
    return output


def serve():
    from fastvideo import VideoGenerator
    from fastvideo.entrypoints.cli.inference_config import build_generate_run_config

    def parse(path):
        return build_generate_run_config(argparse.Namespace(config=str(path)), overrides=None)

    config = parse(BASE).generator
    generator = VideoGenerator.from_config(deepcopy(config))
    print('RQ-LOADED-WARM')
    while True:
        for path in sorted(QUEUE.glob('*.yaml')):
            try:
                output = validate(path)
                run = parse(path)
                if run.generator != config:
                    raise ValueError('Generator differs from the warm profile')
            except Exception as exc:
                print(f'Rejected {path.name}: {type(exc).__name__}: {exc}')
                path.rename(QUEUE / 'rejected' / f'{time.time_ns()}-{path.name}')
                continue
            print('Rendering', path.name)
            try:
                generator.generate(run.request)
                if not output.is_file() or output.stat().st_size == 0:
                    raise RuntimeError('Missing or empty output')
            except Exception:
                path.rename(QUEUE / 'rejected' / f'{time.time_ns()}-{path.name}')
                raise
            path.rename(QUEUE / 'done' / path.name)
            print('Saved', output)
        time.sleep(20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', type=Path, metavar='JOB', help='validate one job without loading H3')
    args = parser.parse_args()
    if args.check:
        print('Job passes local checks. Expected output:', validate(args.check))
        return
    import fcntl

    for folder in (QUEUE / 'done', QUEUE / 'rejected', Path('inputs'), Path('outputs')):
        folder.mkdir(parents=True, exist_ok=True)
    with (QUEUE / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        serve()


if __name__ == '__main__':
    main()
