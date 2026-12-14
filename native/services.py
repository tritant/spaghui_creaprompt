"""SpaghUI equivalents of the ComfyUI services the original CreaPrompt code uses.

``creaprompt.py`` imports ``web`` and ``PromptServer`` (aiohttp routes on the
ComfyUI app), ``folder_paths.models_dir`` and
``comfy.model_management.get_torch_device()`` from here.
"""
import threading
import time
from types import SimpleNamespace

from app_paths import PROJECT_ROOT
from node_extensions import Routes, web

ROUTES = Routes()

# Filled by the node declarations: ComfyUI class name -> /object_info entry.
OBJECT_INFO = {}


class EventLog:
    """Server-to-browser events (the former PromptServer.send_sync websocket),
    read by the web adapter with short polls."""
    MAX_EVENTS = 256

    def __init__(self):
        self.lock = threading.Lock()
        self.events = []
        self.sequence = 0
        self.session = '%x' % time.time_ns()

    def publish(self, event, data):
        import json
        try:
            payload = json.loads(json.dumps(data, default=str))
        except (TypeError, ValueError):
            payload = {'unserializable': True}
        with self.lock:
            self.sequence += 1
            self.events.append({'seq': self.sequence, 'type': str(event), 'detail': payload})
            del self.events[:-self.MAX_EVENTS]

    def read(self, after):
        with self.lock:
            first = self.events[0]['seq'] if self.events else self.sequence + 1
            return {'session': self.session, 'sequence': self.sequence,
                    'lost': after + 1 < first and after < self.sequence and after != -1,
                    'events': [e for e in self.events if e['seq'] > after] if after >= 0 else []}


EVENTS = EventLog()


@ROUTES.get('/creaprompt/__events')
async def _poll_events(request):
    try:
        after = int(request.query.get('after', '-1'))
    except ValueError:
        after = -1
    return web.json_response(EVENTS.read(after))


@ROUTES.get('/creaprompt/__object_info')
async def _object_info(request):
    return web.json_response(OBJECT_INFO)


class _Router:
    """``app.router`` of aiohttp: the original routes keep their paths.

    SpaghUI's server answers GET and POST only; the web adapter sends other
    methods as a POST (``X-HTTP-Method-Override``), so a DELETE route is
    registered as a POST that checks that header.
    """

    def add_get(self, path, handler):
        ROUTES.get(path)(handler)

    def add_post(self, path, handler):
        ROUTES.post(path)(handler)

    def add_delete(self, path, handler):
        async def tunneled(request):
            if str(request.headers.get('X-HTTP-Method-Override', '')).upper() != 'DELETE':
                return web.json_response({'error': 'Method not allowed.'}, status=405)
            return await handler(request)
        ROUTES.post(path)(tunneled)


class _Server:
    app = SimpleNamespace(router=_Router())
    routes = ROUTES

    @staticmethod
    def send_sync(event, data, sid=None):
        EVENTS.publish(event, data)


class PromptServer:
    instance = _Server()


# ``folder_paths.models_dir``: SpaghUI's model folder (models/LLM for the Enhancer).
folder_paths = SimpleNamespace(models_dir=str(PROJECT_ROOT / 'models'))


def get_torch_device():
    import torch
    if torch.cuda.is_available():
        return torch.device('cuda', torch.cuda.current_device())
    if getattr(torch.backends, 'mps', None) is not None and torch.backends.mps.is_available():
        return torch.device('mps')
    return torch.device('cpu')


comfy = SimpleNamespace(model_management=SimpleNamespace(get_torch_device=get_torch_device))
