"""Share equivalent native Ref routes only within one generated SV class."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
import re


@cache
def _closed_function_signature(types):
    return not any(re.search(r'\btype\b|[{}]|\b(?:this|super)\s*\.', native) for native in types)


@cache
def _portable_binding_declaration(declaration):
    # Unqualified user types/constants may rely on the projection's inherited
    # scope. Only builtins and explicitly qualified names can leave that scope.
    if not _closed_function_signature((declaration,)):
        return False
    text = re.sub(r'\b[A-Za-z_]\w*(?:::[A-Za-z_]\w*)+\b', '', declaration)
    return all(word in {'var', 'ref', 'const', 'input', 'output', 'inout',
                        'signed', 'unsigned', 'bit', 'logic', 'reg', 'byte',
                        'shortint', 'int', 'longint', 'integer', 'time', 'real',
                        'shortreal', 'realtime', 'string', 'event', 'chandle'}
               or word == '_svx__held' or re.fullmatch(r'_svx__source_\d+', word)
               for word in re.findall(r'[A-Za-z_]\w*', text))


_routes = ContextVar('svx_ref_route_generation', default=None)


@contextmanager
def ref_route_scope(*, controllers_only=False, shared_leases=None, external_leases=None,
                    static_bindings=None, shared_slots=False):
    state = {'roots': {}, 'root_names': {}, 'root_prototypes': {}, 'root_geometry': {},
                         'root_name_variance': True,
                         'root_bodies': set(), 'root_targets': {}, 'root_signature_groups': {},
                         'root_signature_metadata': {}, 'leases': {}, 'lease_targets': {},
                         'lease_stages': {}, 'lease_selectors': {}, 'lease_target_groups': {},
                         'dispatch_bodies': {}, 'fixed_members': {},
                         'root_formals': {}, 'receivers': {}, 'parameters': {},
                         'function_controllers': set(), 'accessors': {}, 'accessor_bodies': set(),
                         'slot_accessors': {'bodies': set(), 'entries': {}} if shared_slots else None,
                         'accessor_profiles': None, 'function_pumps': {},
                         'function_pump_bodies': set(), 'function_pump_profiles': None,
                         'root_helper_families': set(), 'external_leases': external_leases,
                         'task_pump_routes': {}, 'native_acquisitions': {},
                         'native_acquisition_profiles': None, 'capture_templates': {}}
    if controllers_only:
        state = {kind: value if kind == 'function_controllers' else None for kind, value in state.items()}
    if shared_leases is not None:
        state = {kind: shared_leases.setdefault(kind, {}) if kind in
                 {'lease_targets', 'lease_stages', 'lease_selectors', 'lease_target_groups',
                  'dispatch_bodies'} else None for kind in state}
    state['static_bindings'] = static_bindings
    token = _routes.set(state)
    try:
        yield
    finally:
        _routes.reset(token)


def route_cache(kind):
    state = _routes.get()
    return state[kind] if state is not None else None


class RefCaptureTemplates:
    """Compact unavoidable lifetime scaffolding without adding SV call layers."""

    def __init__(self, formals, render):
        self.formals, self.render = formals, render
        self.body = render(*formals)
        self.entries = {}

    def add(self, actuals):
        marker = f'_svx__CAPTURE_LIFETIME_{len(self.entries)}'
        self.entries[marker] = actuals
        return [marker]

    def finish(self, lines, owner):
        used = [(index, line.strip()) for index, line in enumerate(lines)
                if '_svx__CAPTURE_LIFETIME_' in line and line.strip() in self.entries]
        if not used:
            return lines
        shared = len(used) > 1
        result = list(lines)
        if not shared:
            index, marker = used[0]
            line = lines[index]
            indent = line[:len(line) - len(line.lstrip())]
            result[index:index + 1] = [indent + item for item in self.render(*self.entries[marker])]
            return result
        from .generated_names import name_for
        name = name_for(('ref_capture_lifetime', owner), lambda: 'ref_capture_lifetime_' + owner.rsplit('/', 1)[-1])
        continuation = ' ' + chr(92)
        definition = [f'`define {name}({", ".join(self.formals)})' + continuation,
                      *(line + continuation for line in self.body[:-1]), self.body[-1], '']
        for index, marker in used:
            line = lines[index]
            indent = line[:len(line) - len(line.lstrip())]
            result[index] = indent + '`' + name + '(' + ', '.join(self.entries[marker]) + ')'
        return [*definition, *result, '`undef ' + name, '']


def accessor_key(method, parameter):
    return (method.is_static, parameter.direction, parameter.type_binding,
            parameter.ref_layout_json, parameter.handle)


def native_acquisition_key(method, parameter):
    # Source identity stays in its capture activation and diagnostic argument;
    # only holders with the same typed roots and complete target contracts share.
    if method.timing != 'task' or not method.ref_native_candidates:
        return None
    roots = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    if any(p.ref_layout_json is None for p in roots):
        return None
    targets = tuple((target.canonical_id, target.parameters, target.timing,
                     target.is_static, target.ref_receiver_id, target.ref_native_receiver,
                     target.ref_capture_id) for target in method.ref_native_candidates)
    key = method.is_static, roots, parameter, targets
    try:
        hash(key)
    except TypeError:
        return None
    return key


def _uniform_root_names(methods, targets):
    names_by_arity = {}
    for group in (methods, targets):
        for method in group:
            names = tuple(parameter.name for parameter in method.parameters
                          if parameter.direction in {'ref', 'const ref'})
            if names and names_by_arity.setdefault(len(names), names) != names:
                return False
    return True


def prepare_ref_accessors(methods, *, targets=None):
    state = _routes.get()
    if state is None or state['accessors'] is None:
        return
    if targets is not None:
        methods = tuple(methods)
        targets = tuple(targets)
        state['root_name_variance'] = not _uniform_root_names(methods, targets)
        from .ref_roots import prepare_root_signatures
        prepare_root_signatures(targets)
    counts = {}
    pumps = {}
    acquisitions = {}
    for method in methods:
        if method.timing == 'function' and method.ref_function_family is not None:
            pumps[method.ref_function_family] = pumps.get(method.ref_function_family, 0) + 1
        for parameter in method.parameters:
            if parameter.direction in {'ref', 'const ref'}:
                key = native_acquisition_key(method, parameter)
                if key is not None:
                    acquisitions[key] = acquisitions.get(key, 0) + 1
                key = accessor_key(method, parameter)
                try:
                    counts[key] = counts.get(key, 0) + 1
                except TypeError:
                    continue
    state['accessor_profiles'] = {key for key, count in counts.items() if count > 1}
    state['function_pump_profiles'] = {key for key, count in pumps.items() if count > 1}
    state['native_acquisition_profiles'] = {key for key, count in acquisitions.items() if count > 1}


def shared_function_pump(method):
    cache = route_cache('function_pumps')
    if cache is None or method.ref_function_family is None:
        return None
    profiles = route_cache('function_pump_profiles')
    if profiles is not None and method.ref_function_family not in profiles:
        return None
    return cache.setdefault(method.ref_function_family, '_svx__function_pump_' + method.name)
