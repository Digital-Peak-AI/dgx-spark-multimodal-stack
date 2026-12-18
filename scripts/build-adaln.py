"""Build or verify a local FastH3 Omni Ref2VA AdaLN table. Linux, one CPU thread."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = ROOT / 'models/h3-omni'
DIT = CHECKPOINT / 'transformer_ref'
TARGET = ROOT / 'runtime/ref2va-adaln.pt'
RECEIPT = TARGET.with_suffix('.json')
manifest = json.loads((ROOT / 'components.json').read_text(encoding='utf-8'))
pack, = (p for p in manifest['models'] if p['group'] == 'h3-omni')


def fingerprint():
    # Full verification runs before building. At startup check for local file
    # replacement without hashing tens of GB of weights on every service start.
    stats = {}
    for entry in pack['files']:
        name = entry['path']
        info = (CHECKPOINT / name).stat()
        if info.st_size != entry['bytes']:
            raise SystemExit(f'Unexpected size for {name}')
        stats[name] = [info.st_size, info.st_mtime_ns]
    return {'revision': pack['revision'], 'fastvideo': manifest['shared_profile']['fastvideo_revision'],
            'files': stats}


def receipt():
    with TARGET.open('rb') as stream:
        return {**fingerprint(), 'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}


def check_idle():
    available = int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])
    pressure = float(Path('/proc/pressure/memory').read_text().split('full avg10=')[1].split()[0])
    if available < 6 * 1024**2 or pressure > 3:
        raise RuntimeError('Insufficient memory or high pressure. Build on an idle machine.')
    return available


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--check', action='store_true', help='verify the local receipt without loading Torch')
if parser.parse_args().check:
    if not RECEIPT.is_file() or not TARGET.is_file():
        sys.exit('Missing table or receipt. Follow the AdaLN build instructions first.')
    if receipt() != json.loads(RECEIPT.read_text()):
        sys.exit('Table or checkpoint differs from the build receipt. Verify the files and rebuild.')
    print('AdaLN table and local checkpoint receipt match')
    sys.exit(0)

if not __debug__:
    sys.exit('Use Python without -O. The builder requires assertions for numerical verification.')
if any(p.exists() or p.is_symlink() for p in (TARGET, RECEIPT)):
    sys.exit('Move the old table and receipt aside before rebuilding.')
if any(os.getenv('FASTVIDEO_H3_ADALN_' + n) for n in ('CACHE', 'DUMP', 'TABLE')):
    sys.exit('Unset the FastVideo AdaLN variables in the build shell.')
os.umask(0o077)
TARGET.parent.mkdir(exist_ok=True)
print('Initially available MiB', check_idle() // 1024)
initial = fingerprint()
subprocess.run([sys.executable, 'models.py', 'h3-omni', '--verify'], cwd=ROOT, check=True)

# Block all CUDA devices. The FastVideo import graph eagerly imports an unrelated
# CUDA attention extension; no attention kernels are required by the projections.
os.environ['CUDA_VISIBLE_DEVICES'] = ''
import mmap
import resource
import types
import torch
assert not torch.cuda.is_available()
torch.set_num_threads(1)
device = torch.device('cpu')


def cuda_only(*args, **kwargs):
    raise RuntimeError("CUDA attention is disabled in the CPU AdaLN builder")


kernels = types.ModuleType("fastvideo_kernel")
kernels.__file__ = "<CPU-only verification>"
kernels.__path__ = []
kernels.__getattr__ = lambda name: cuda_only
sys.modules[kernels.__name__] = kernels
from fastvideo.layers.mlp import MLP
from fastvideo.layers.visual_embedding import Timesteps
from fastvideo.layers.pdd import PDDModalitySchedule, build_pdd_sampling_plan
from fastvideo.models.dits.minimax_h3 import MiniMaxH3Transformer3DModel as H3
from fastvideo.models.dits.minimax_h3 import MiniMaxH3AdaLayerNormModulation as Modulation
from fastvideo.models.schedulers.scheduling_minimax_h3 import MiniMaxH3Scheduler
from fastvideo.pipelines.basic.minimax_h3 import packing
from fastvideo.pipelines.basic.minimax_h3.reference import MiniMaxH3PreparedReference as Ref

config = json.loads((DIT / 'config.json').read_text())
schedule = json.loads((CHECKPOINT / 'fastvideo_inference.json').read_text())
index = json.loads((DIT / 'diffusion_pytorch_model.safetensors.index.json').read_text())['weight_map']
assert config.get('adaln_rank') is None and config['num_layers'] == 50 and config['hidden_size'] == 5376
assert config['time_embed_dim'] == 2688 and config['pdd_steps'] == schedule['pdd_steps'] == 32
assert schedule['pdd_step_indices'] == list(range(0, 33, 4)) and schedule['transformer_forwards'] == 8
assert schedule['model_type'] == 'ref2va' and schedule['grid_max_t'] == 0.999
assert not torch.is_autocast_enabled()
schedulers = {}
for name, folder in [('video', 'scheduler'), ('audio', 'audio_scheduler')]:
    item = json.loads((CHECKPOINT / folder / 'scheduler_config.json').read_text())
    assert item['_class_name'] == 'MiniMaxH3Scheduler' and item['shift'] == schedule[name + '_scheduler_shift']
    schedulers[name] = MiniMaxH3Scheduler(shift=item['shift'])
plan = build_pdd_sampling_plan(schedule['pdd_step_indices'],
                               {k: PDDModalitySchedule(shift=v.shift) for k,v in schedulers.items()},
                               device=device)
for name, scheduler in schedulers.items():
    scheduler.set_timesteps(sigmas=plan.node_sigmas[name].float(), device=device)
steps = list(zip(schedulers['video'].timesteps.tolist(), schedulers['audio'].timesteps.tolist(), strict=True))
assert len(steps) == 8


def clocks(width, height, frames, visual=True, audio=True):
    refs = []
    if visual:
        refs.append(Ref('image', latent_height=height // 16, latent_width=width // 16))
    if audio:
        refs.append(Ref('audio', has_audio=True, num_audio_latents=90))
    frames = packing.align_num_frames(frames)
    layout = packing.build_ref2va_packed_sequence(
        torch.tensor([1, 0, 1]), refs, packing.video_latent_num_frames(frames),
        height // 16, width // 16, packing.audio_latent_num_frames(frames), tuple(config['patch_size']))
    return [tuple(packing.build_row_timesteps(layout, v, a, max(v, packing.MINIMAX_H3_KEYFRAME_NOISE_AUG),
                                               1.0)[0].tolist()) for v, a in steps]


def expected_keys():
    keys = []
    for visual, audio in [(True, True), (True, False), (False, True)]:
        current = clocks(480, 832, 239, visual, audio)
        assert clocks(832, 480, 239, visual, audio) == current
        if visual and audio:
            # JSON of the eight ordered timestep vectors on the reference CUDA scheduler.
            expected = '9c5d8021df48ff3aae03fced58b3b28d57e065bda9c1f8948287a5be53df5fef'
            assert hashlib.sha256(json.dumps(current).encode('ascii')).hexdigest() == expected, (
                'CPU timesteps differ from the pinned image/audio schedule')
        keys.extend(current)
    assert len(set(keys)) == 24
    return keys


def direct_tensor(key, first=0, rows=None):
    """Read one tensor via aligned direct IO, without filling the DGX page cache."""
    path = DIT / index[key]
    with path.open('rb') as f:
        n = int.from_bytes(f.read(8), 'little')
        assert 0 < n < 2**24
        meta = json.loads(f.read(n))[key]
    assert meta['dtype'] == 'BF16'
    start, stop = meta['data_offsets']
    shape = list(meta['shape'])
    if rows is not None:
        assert first >= 0 and first + rows <= shape[0]
        stride = (stop - start) // shape[0]
        start += first * stride
        stop = start + rows * stride
        shape[0] = rows
    size = stop - start
    start += 8 + n
    padding = start % 4096
    length = (size + padding + 4095) // 4096 * 4096
    buf = mmap.mmap(-1, length)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECT)
    try:
        for pos in range(0, length, 8 * 1024**2):
            chunk = memoryview(buf)[pos:pos+8 * 1024**2]
            count = os.preadv(fd, [chunk], start - padding + pos)
            if count < min(len(chunk), size + padding - pos):
                raise IOError(f'Short read for {key} at {pos}')
    finally:
        os.close(fd)
    return torch.frombuffer(buf, dtype=torch.bfloat16, count=size // 2, offset=padding).view(shape)


def restore(layer, prefix, dtype, first=0, rows=None):
    for name in ('weight', 'bias'):
        data = direct_tensor(prefix + '.' + name, first, rows)
        assert data.shape == getattr(layer, name).shape
        setattr(layer, name, torch.nn.Parameter(data.to(dtype=dtype), requires_grad=False))


def embeddings():
    times = expected_keys()
    proj = Timesteps(config['freq_dim'], flip_sin_to_cos=True, downscale_freq_shift=0)
    with torch.device('meta'):
        mlp = MLP(config['freq_dim'], config['time_embed_hidden_dim'], config['time_embed_dim'], act_type='silu')
    restore(mlp.fc_in, 'time_embedder.linear_1', torch.float32)
    restore(mlp.fc_out, 'time_embedder.linear_2', torch.float32)
    result = {}
    for t in times:
        inp = torch.tensor(t, device=device, dtype=torch.float32)
        temb = mlp(proj(inp))
        assert temb.dtype == torch.float32 and list(temb.shape) == [len(t), 2688]
        result[(tuple(inp.reshape(-1).tolist()), tuple(temb.shape), str(temb.dtype))] = temb
    print('Distinct keys per block', len(result), 'fp32 matmul', torch.get_float32_matmul_precision())
    return result


def new_projection():
    with torch.device('meta'):
        return Modulation(config['time_embed_dim'], config['hidden_size']).eval()


def project_one(i, inputs):
    # Each output row is an independent dot product. Tile the output dimension
    # only. Preserve all 2688 input elements and the exact per-key batch shapes.
    tile_hidden = 128
    rows = 6 * 3 * tile_hidden
    width = 6 * 3 * config['hidden_size']
    assert width % rows == 0
    saved = {repr(k):torch.empty(len(k[0]), width, dtype=torch.bfloat16) for k in inputs}
    for first in range(0, width, rows):
        if first % (rows * 7) == 0:
            check_idle()
        with torch.device('meta'):
            layer = Modulation(config['time_embed_dim'], tile_hidden).eval()
        restore(layer.linear, f'transformer_blocks.{i}.adaln_proj.linear', torch.bfloat16, first, rows)
        direct = {key:torch.cat(layer(temb), dim=-1).view(len(key[0]), rows)
                  for key,temb in inputs.items()}
        layer.enable_host_cache(keep_resident=True)
        for key, temb in inputs.items():
            layer._cache_key = key
            layer(temb)
            actual = layer._modulation_cache[key]
            assert torch.equal(actual, direct[key]) and torch.isfinite(actual).all().item(), (i, first, key)
            saved[repr(key)][:,first:first+rows].copy_(actual)
        del layer, direct
    return saved


def digest(t):
    return hashlib.sha256(memoryview(t.contiguous().view(torch.uint8).numpy())).digest()


@torch.inference_mode()
def build():
    inputs = embeddings()
    outputs = {}
    min_mem = check_idle()
    for i in range(config['num_layers']):
        min_mem = min(min_mem, check_idle())
        outputs[i] = project_one(i, inputs)
        if i == 0 or (i + 1) % 10 == 0:
            print('Verified blocks', i+1, 'low available MiB', min_mem // 1024,
                  'RSS peak MiB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    checks = {(i,k):digest(t) for i, block in outputs.items() for k,t in block.items()}
    check_idle()
    with TARGET.open('xb') as stream:
        torch.save(outputs, stream)
        stream.flush()
        os.fsync(stream.fileno())
    del outputs
    assert not torch.cuda.is_initialized()

    # Exercise the installed table loader with the same absent projection parameters as fsdp_load.
    blocks = []
    for i in range(config['num_layers']):
        m = new_projection()
        m.linear.register_parameter('weight', None)
        m.linear.register_parameter('bias', None)
        blocks.append(SimpleNamespace(adaln_proj=m))
    fixture = SimpleNamespace(transformer_blocks=blocks)
    H3.enable_adaln_host_cache(fixture, str(TARGET))
    assert fixture._adaln_host_cache
    check_idle()
    H3._move_adaln_tables(fixture, device)
    tested = 0
    for i, block in enumerate(blocks):
        m = block.adaln_proj
        assert m._host_weight is None and m._host_bias is None
        assert set(m._modulation_cache) == set(inputs)
        for key, temb in inputs.items():
            m._cache_key = key
            restored = torch.cat(m(temb), dim=-1).view(len(key[0]), -1)
            assert digest(restored.cpu()) == checks[i,repr(key)], (i,key)
            tested += 1
    assert tested == len(checks) and not torch.cuda.is_initialized()
    print('SUCCESS reloaded and verified', tested, 'projections. Bytes:', TARGET.stat().st_size,
          'CUDA initialized:', torch.cuda.is_initialized(),
          'RSS peak MiB:', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    print('Available MiB:', check_idle() // 1024)


if __name__ == '__main__':
    build()
    assert fingerprint() == initial, 'Checkpoint changed during build'
    with RECEIPT.open('x') as stream:
        json.dump(receipt(), stream, indent=2)
    print('Wrote', TARGET.name, 'and', RECEIPT.name)
