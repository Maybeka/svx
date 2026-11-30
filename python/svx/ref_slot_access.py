"""Share local-slot operations without moving them out of their lexical owner."""
from dataclasses import replace
import json

from .generated_names import name_for


def _key(parameter):
    return parameter.type_binding, parameter.handle, parameter.ref_layout_json


class SlotAccessDefinitions:
    def __init__(self, owner, methods, *, callbacks=None):
        self.owner = owner
        self.methods = methods
        self.counts = None
        self.names = {}
        self.callbacks = callbacks or {}

    def _prepare(self):
        self.counts = {}
        seen = set()
        for method in self.methods:
            if method.pure_virtual or method.canonical_id in seen:
                continue
            seen.add(method.canonical_id)
            for parameter in method.parameters:
                if parameter.direction not in {'ref', 'const ref'}:
                    continue
                try:
                    key = _key(parameter)
                    callback = self.callbacks.get((method.canonical_id, parameter.name))
                    if callback is not None and callback[0] == key:
                        continue
                    self.counts[key] = self.counts.get(key, 0) + 1
                except TypeError:
                    continue
        self.methods = None

    def bind(self, method, parameter, alias, declaration, codec):
        from .inheritance import _emit_sv_ref_typed_access

        # Repeating a named type is an alias; repeating an inline enum/aggregate
        # may create a fresh nominal type. Leave those declarations untouched.
        if not self.owner or '{' in declaration:
            return None
        callback = self.callbacks.get((method.canonical_id, parameter.name))
        if callback is not None and callback[0] == _key(parameter):
            _, name, contextual = callback
            context = (', ' + json.dumps(method.canonical_id + '.' + parameter.name, ensure_ascii=False)) if contextual else ''
            return [], f'{self.owner}::{name}(value, operation, ok, error{context})'
        if self.counts is None:
            self._prepare()
        key = _key(parameter)
        try:
            if self.counts.get(key, 0) < 2:
                return None
            previous = self.names.get(key)
        except TypeError:
            return None
        lines = []
        if previous is None:
            previous = name_for(('ref_slot_access', self.owner, key),
                                lambda: 'slot_access_' + parameter.name)
            self.names[key] = previous
            lines = _emit_sv_ref_typed_access(replace(method, is_static=True), previous,
                f'ref {alias} value', codec, method.canonical_id + '.' + parameter.name,
                handle=parameter.handle,
                native_layout=json.loads(parameter.ref_layout_json) if parameter.ref_layout_json else None,
                source_context=True)
        context = json.dumps(method.canonical_id + '.' + parameter.name, ensure_ascii=False)
        call = f'{self.owner}::{previous}(value, operation, ok, error, {context})'
        return lines, call
