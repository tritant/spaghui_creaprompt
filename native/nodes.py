"""SpaghUI node declarations built from the original CreaPrompt classes.

Widgets and sockets come straight from each class's INPUT_TYPES, so the
original definitions stay the single source of truth. Values are converted at
the boundary; the original FUNCTION runs unchanged.
"""
import re
import secrets
import subprocess

from .services import OBJECT_INFO

SEED_MODES = ('fixed', 'increment', 'decrement', 'randomize')
SEED_CONTROL = 'control_after_generate'
FIELD_KINDS = {'STRING': 'text', 'INT': 'number', 'FLOAT': 'number', 'BOOLEAN': 'boolean'}
PORT_TYPES = {'STRING': 'text', 'INT': 'number', 'FLOAT': 'number', 'BOOLEAN': 'boolean', 'IMAGE': 'image'}


class _Input:
    def __init__(self, key, spec, optional, label):
        self.key, self.optional, self.label = key, optional, label
        self.type = spec[0]
        self.options = spec[1] if len(spec) > 1 else {}
        self.is_combo = isinstance(self.type, (list, tuple))
        self.is_socket = not self.is_combo and (self.type not in FIELD_KINDS or bool(self.options.get('forceInput')))
        # ``"input": False`` marks the internal JSON widget (it never takes a link).
        self.is_widget_port = not self.is_socket and self.options.get('input', True) is not False

    def field(self):
        if self.is_combo:
            return {'kind': 'select', 'label': self.label, 'default': self.options.get('default', self.type[0]),
                    'options': [(item, str(item)) for item in self.type], 'optional': False}
        spec = {'kind': FIELD_KINDS[self.type], 'label': self.label, 'optional': False,
                'default': self.options.get('default', '' if self.type == 'STRING' else False if self.type == 'BOOLEAN' else 0)}
        if self.type == 'STRING':
            spec.update(multiline=bool(self.options.get('multiline')), maximumLength=4 * 1024 * 1024)
        if self.type in ('INT', 'FLOAT'):
            spec.update(minimum=self.options.get('min'), maximum=self.options.get('max'),
                        step=1 if self.type == 'INT' else self.options.get('step', 0.01))
        return spec

    def value(self, value):
        """A linked or stored value, shaped like the original widget's value."""
        if self.type == 'IMAGE':
            return image_to_tensor(value)
        if self.is_combo:
            return next((choice for choice in self.type if str(choice) == str(value)), str(value))
        try:
            if self.type == 'INT':
                if isinstance(value, str) and re.fullmatch(r'[+-]?\d+', value.strip()):
                    return int(value)
                return int(value) if isinstance(value, int) else int(round(float(value)))
            if self.type == 'FLOAT':
                return float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'“{self.label}” needs a number, got {value!r}.') from exc
        if self.type == 'BOOLEAN':
            return value.strip().lower() not in ('', '0', 'false', 'no', 'off') if isinstance(value, str) else bool(value)
        if self.type == 'STRING':
            return '' if value is None else str(value)
        return value


def image_to_tensor(value):
    """SpaghUI image, image sequence or video -> ComfyUI IMAGE float [frames,H,W,3]."""
    import numpy as np
    import torch
    from PIL import Image
    from graph_values import Series
    if value is None or torch.is_tensor(value):
        return value
    if isinstance(value, Image.Image):
        frames = [value]
    elif isinstance(value, Series):
        frames = list(value)
    else:
        return _video_to_tensor(value)
    arrays = [np.asarray(frame.convert('RGB'), dtype=np.float32) / 255.0 for frame in frames]
    return torch.from_numpy(np.stack(arrays))


def _video_to_tensor(value, max_frames=32):
    """A SpaghUI video -> the frames the Enhancer looks at.

    The original samples at most 32 frames (``enhancer_tensor_to_pil``) from
    the IMAGE batch; the same frames are picked here so a long video is not
    held in memory as float frames.
    """
    import numpy as np
    import torch
    path = getattr(value, 'path', None)
    if path is None:
        raise ValueError('Expected an image, an image sequence or a video.')
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg = 'ffmpeg'
    probe = subprocess.run([ffmpeg, '-hide_banner', '-i', str(path)], capture_output=True, text=True)
    found = re.search(r'Stream #.*Video:.*?(\d{2,5})x(\d{2,5})', probe.stderr)
    if not found:
        raise ValueError(f'Cannot read video stream: {path}')
    width, height = int(found.group(1)), int(found.group(2))
    raw = subprocess.run([ffmpeg, '-v', 'error', '-i', str(path), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, height, width, 3)
    total = frames.shape[0]
    if total > max_frames:
        step = total / max_frames
        frames = frames[[int(i * step) for i in range(max_frames)]]
    return torch.from_numpy(frames.astype(np.float32) / 255.0)


def declare(kind, cls, comfy_name, name, *, icon='✦', category='CreaPrompt', description='', labels=None,
            accepted=None, volatile=False, editor=None):
    """Build a SpaghUI Node running ``cls().FUNCTION`` on converted values."""
    from graph_values import Series
    from nodes import Node
    labels = labels or {}
    schema = cls.INPUT_TYPES()
    inputs = [_Input(key, spec, section == 'optional', labels.get(key, key.replace('_', ' ')))
              for section in ('required', 'optional') for key, spec in (schema.get(section) or {}).items()]
    sockets = [item for item in inputs if item.is_socket]
    widgets = [item for item in inputs if not item.is_socket]
    widget_ports = [item for item in widgets if item.is_widget_port]
    fields = {}
    seed_controls = {}
    for item in widgets:
        fields[item.key] = item.field()
        # ComfyUI adds a "control after generate" combo right below seed widgets.
        if item.type == 'INT' and (item.options.get('control_after_generate') or item.key in ('seed', 'noise_seed')):
            seed_controls[item.key] = SEED_CONTROL
            default = item.options.get('control_after_generate')
            fields[SEED_CONTROL] = {'kind': 'select', 'label': SEED_CONTROL, 'optional': False,
                                    'default': default if default in SEED_MODES else 'randomize',
                                    'options': [(mode, mode) for mode in SEED_MODES]}
    fields['__comfy_state'] = {'kind': 'text', 'label': 'Node state', 'default': '', 'optional': False,
                               'hidden': True, 'maximumLength': None}
    names = getattr(cls, 'RETURN_NAMES', None) or tuple(t.lower() for t in cls.RETURN_TYPES)
    is_list = tuple(getattr(cls, 'OUTPUT_IS_LIST', ()) or (False,) * len(names))
    ports = sockets + widget_ports
    OBJECT_INFO[comfy_name] = _object_info(kind, cls, comfy_name, name, category, description, schema,
                                           names, is_list, seed_controls, widget_ports)

    def run_original(args):
        result = getattr(cls(), cls.FUNCTION)(**args)
        if isinstance(result, dict):
            result = result.get('result', ())
        return result

    def process(params, *linked, node_context=None, checkpoint=None):
        args = {item.key: item.value(params.get(item.key, fields[item.key]['default'])) for item in widgets}
        mapped = {}
        for item, value in zip(ports, linked, strict=True):
            if value is None:
                continue
            if isinstance(value, Series) and item.type != 'IMAGE':
                # A list on a scalar socket: ComfyUI runs the node once per item.
                mapped[item.key] = [item.value(entry) for entry in value]
            else:
                args[item.key] = item.value(value)
        for item in sockets:
            if not item.optional and item.key not in args and item.key not in mapped:
                raise ValueError(f'Connect “{item.label}”.')
        lengths = {len(values) for values in mapped.values()}
        if len(lengths) > 1:
            raise ValueError('Connected lists must have the same length.')
        if checkpoint is not None:
            checkpoint()
        if not mapped:
            results = [run_original(args)]
        else:
            results = []
            for index in range(lengths.pop()):
                if checkpoint is not None:
                    checkpoint()
                results.append(run_original({**args, **{key: values[index] for key, values in mapped.items()}}))
        outputs = {}
        for position, (key, kind_name) in enumerate(zip(names, cls.RETURN_TYPES)):
            if is_list[position]:
                # OUTPUT_IS_LIST: one SpaghUI sequence; downstream nodes run once per item.
                items = [_output(kind_name, entry) for result in results for entry in result[position]]
                outputs[key] = Series(len(items), items.__getitem__)
            elif len(results) == 1:
                outputs[key] = _output(kind_name, results[0][position])
            else:
                items = [_output(kind_name, result[position]) for result in results]
                outputs[key] = Series(len(items), items.__getitem__)
        if node_context is not None:
            node_context.params = {key: params.get(key, spec['default']) for key, spec in fields.items()}
            node_context.save({})
        return outputs

    def next_seeds(params):
        changes = {}
        for key, control in seed_controls.items():
            mode = params.get(control, fields[control]['default'])
            if mode not in ('increment', 'decrement', 'randomize'):
                continue
            spec = fields[key]
            low = int(spec['minimum']) if spec['minimum'] is not None else 0
            high = int(spec['maximum']) if spec['maximum'] is not None else 2 ** 50
            try:
                value = int(params.get(key, spec['default']))
            except (TypeError, ValueError):
                value = int(spec['default'])
            if mode == 'randomize':
                value = low + secrets.randbelow(high - low + 1)
            else:
                value += 1 if mode == 'increment' else -1
            changes[key] = max(low, min(high, value))
        return changes

    return Node(
        name, icon, category, process,
        ports=tuple((item.key, item.label) for item in ports),
        fields=fields,
        outputs=tuple((key, labels.get(key, key.replace('_', ' '))) for key in names),
        port_types={item.key: 'text' if item.is_combo else PORT_TYPES.get(item.type, item.type.lower()) for item in ports},
        accepted_port_types=accepted or {},
        output_types={key: PORT_TYPES.get(t, t.lower()) for key, t in zip(names, cls.RETURN_TYPES)},
        optional_ports=frozenset(item.key for item in ports if item.optional or item.is_widget_port),
        description=description, group='CreaPrompt', collects=True, preserve_mode=True, editor=editor,
        uses_checkpoint=True, uses_node_context=True, volatile=volatile,
        prepare_queue=next_seeds if seed_controls else None,
        run_target=bool(getattr(cls, 'OUTPUT_NODE', False)))


def _output(kind, value):
    if kind == 'INT':
        return int(value)
    if kind == 'FLOAT':
        return float(value)
    if kind == 'STRING':
        return str(value)
    return value


def _object_info(kind, cls, comfy_name, name, category, description, schema, names, is_list, seed_controls,
                 widget_ports):
    import json

    def jsonable(value):
        try:
            json.dumps(value)
            return value
        except TypeError:
            return str(value)
    sections = {}
    for section in ('required', 'optional'):
        sections[section] = {
            key: [list(spec[0]) if isinstance(spec[0], (list, tuple)) else spec[0],
                  {k: jsonable(v) for k, v in (spec[1] if len(spec) > 1 else {}).items()}]
            for key, spec in (schema.get(section) or {}).items()}
    return {
        'name': comfy_name, 'display_name': name, 'category': category, 'description': description,
        'input': sections, 'input_order': {s: list(sections[s]) for s in ('required', 'optional')},
        'output': list(cls.RETURN_TYPES), 'output_name': list(names), 'output_is_list': list(is_list),
        'output_node': bool(getattr(cls, 'OUTPUT_NODE', False)),
        'python_module': 'custom_nodes.spaghui_creaprompt',
        'spaghui_kind': kind, 'spaghui_outputs': list(names),
        'spaghui_seed_controls': dict(seed_controls),
        'spaghui_widget_ports': [item.key for item in widget_ports],
    }
