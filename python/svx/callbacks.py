"""Public generation boundary for synchronous SV framework callbacks.

The generated endpoint owns SVX's private object and DPI plumbing. Consumers
declare callbacks and compose that endpoint into their SV class;
they do not implement dispatcher interfaces or manufacture call records.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
from dataclasses import dataclass

from .errors import SVXInheritanceError


_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_CLASS_ID = re.compile(r"py://[A-Za-z_][A-Za-z0-9_./]*\Z")
_RESERVED = frozenset({"new", "_svx__sv_invoke", "_svx__object_id", "_svx__class_id"})
_CONSTRUCTOR_PREFIX = 'svx-callback-create:'


def _resolve_constructor_selector(selector: str) -> str:
    """Check a generated callback shape, then use the normal object factory."""
    data = json.loads(selector.removeprefix(_CONSTRUCTOR_PREFIX))
    if not isinstance(data, dict) or set(data) not in (
        {'class_id', 'callbacks'}, {'class_id', 'callbacks', 'services'},
    ):
        raise SVXInheritanceError('invalid callback constructor selector')
    class_id = data['class_id']
    if not isinstance(class_id, str) or class_id not in _registered:
        raise SVXInheritanceError(f'unregistered callback class: {class_id!r}')
    adapter = _registered[class_id][0]
    expected = [item.shape() for item in adapter.callbacks]
    if data['callbacks'] != expected or data.get('services', []) != adapter._service_shape():
        raise SVXInheritanceError(f'callback contract does not match compiled bridge: {class_id}')
    return class_id


@dataclass(frozen=True)
class Callback:
    """One Python callback exposed to SV; defaults to a void, no-argument call."""

    name: str
    timing: str
    _signature: str = ""

    def __post_init__(self) -> None:
        if not _IDENT.fullmatch(self.name) or self.name in _RESERVED:
            raise ValueError(f"invalid callback name: {self.name!r}")
        if self.timing not in {"function", "task"}:
            raise ValueError("callback timing must be 'function' or 'task'")

    @classmethod
    def from_method(cls, method):
        """Reuse a declared `@svx.inheritance_method` value signature."""
        declaration = getattr(method, '__svx_inheritance_method__', None)
        if declaration is None or not inspect.isfunction(method):
            raise TypeError("typed callback requires a declared instance inheritance method")
        item = cls(method.__name__, declaration['timing'], json.dumps(declaration, sort_keys=True))
        parsed = item._method('py://svx/callback/Validation')
        if (parsed.is_static or parsed.pure_virtual or parsed.return_handle is not None or
                any(p.handle is not None or p.direction in {'ref', 'const ref'} for p in parsed.parameters)):
            raise TypeError("typed callback requires a concrete instance value signature without handles or Ref")
        return item

    def shape(self):
        return [self.name, self.timing, *(
            [hashlib.sha256(self._signature.encode()).hexdigest()] if self._signature else [])]

    def _method(self, class_id):
        from .inheritance import _parse_method

        return _parse_method({"name": self.name, "canonical_id": class_id + '#' + self.name,
                              **json.loads(self._signature)}, class_id, f"callback {self.name}")

    def render_sv_override(self, endpoint: str) -> str:
        """Forward a native virtual method to a bound callback, else to its base."""
        if not self._signature or not _IDENT.fullmatch(endpoint):
            raise ValueError("native override requires a typed callback and an endpoint member")
        from .inheritance import _sv_parameters, _sv_return_type

        method = self._method('py://svx/callback/Override')
        arguments = ', '.join(p.name for p in method.parameters)
        returns = 'return ' if method.return_type is not None else ''
        kind = 'task' if self.timing == 'task' else f'function {_sv_return_type(method)}'
        return "\n".join((
            f"  virtual {kind} {self.name}({_sv_parameters(method)});",
            f"    if (this.{endpoint} == null) {returns}super.{self.name}({arguments});",
            f"    else {returns}this.{endpoint}.{self.name}({arguments});",
            f"  end{self.timing}",
        ))

    def _render_service_prototype(self):
        from .inheritance import _sv_parameters, _sv_return_type

        method = self._method('py://svx/callback/Service')
        return f'  pure virtual function {_sv_return_type(method)} {self.name}({_sv_parameters(method)});'


@dataclass(frozen=True)
class CallbackAdapter:
    """Generate an SV-owned Python companion for an external framework.

    Construction is a nonblocking SV function. A task callback may use ordinary
    SVX timing; a function callback cannot wait or start an SV process. Services
    can be no-argument operations or typed functions on the same companion.
    Typed calls reuse the inheritance generator's value-call protocol.
    """

    class_id: str
    callbacks: tuple[Callback, ...]
    services: tuple[str, ...] = ()
    typed_services: tuple[Callback, ...] = ()

    def __post_init__(self) -> None:
        if not _CLASS_ID.fullmatch(self.class_id):
            raise ValueError(f"invalid callback class ID: {self.class_id!r}")
        if not isinstance(self.callbacks, tuple) or not all(
            isinstance(item, Callback) for item in self.callbacks
        ):
            raise TypeError("callbacks must be a tuple of Callback declarations")
        names = [item.name for item in self.callbacks]
        if len(names) != len(set(names)):
            raise ValueError("callback names must be unique")
        if (not isinstance(self.services, tuple)
                or any(not isinstance(name, str) or not _IDENT.fullmatch(name) or name in _RESERVED
                       for name in self.services)
                or len(self.services) != len(set(self.services))):
            raise ValueError("services must be a tuple of unique SV function names")
        if not isinstance(self.typed_services, tuple) or any(
                not isinstance(item, Callback) or not item._signature or item.timing != 'function'
                for item in self.typed_services):
            raise TypeError("typed_services must be a tuple of declared value functions")
        service_names = (*self.services, *(item.name for item in self.typed_services))
        if len(service_names) != len(set(service_names)):
            raise ValueError("native service names must be unique")

    def _service_shape(self):
        return [*self.services, *(item.shape() for item in self.typed_services)]

    @staticmethod
    def call_service(companion: object, name: str, /, **values):
        """Call a declared native function with its named arguments."""
        endpoint = getattr(companion, '_svx__callback_service_endpoint', None)
        if endpoint is None:
            raise SVXInheritanceError('native callback service requires an SV-owned companion')
        adapter, object_id = endpoint
        if name not in adapter.services and all(item.name != name for item in adapter.typed_services):
            raise SVXInheritanceError(f'undeclared native callback service: {name!r}')
        from .inheritance import invoke_sv

        return invoke_sv(object_id, f'{adapter.class_id}#@service:{name}', values)

    def register_type(self, python_type: type) -> None:
        """Register the companion source without changing its Python prototype."""
        from . import inheritance
        from .callback_context import blocking_operations_disallowed

        if not isinstance(python_type, type):
            raise TypeError("callback companion must be a Python class")
        try:
            inspect.signature(python_type).bind()
        except TypeError as error:
            raise TypeError("callback companion requires no constructor arguments") from error
        for initializer in (python_type.__new__, python_type.__init__):
            if inspect.iscoroutinefunction(initializer) or inspect.isgeneratorfunction(initializer):
                raise TypeError("callback construction must execute synchronously")
        for callback in self.callbacks:
            descriptor = inspect.getattr_static(python_type, callback.name)
            if isinstance(descriptor, (staticmethod, classmethod)) or not callable(descriptor):
                raise TypeError(f"{callback.name} must be an instance method")
            if inspect.iscoroutinefunction(descriptor) or inspect.isgeneratorfunction(descriptor):
                raise TypeError(f"{callback.name} must execute synchronously")
            if callback._signature:
                if Callback.from_method(descriptor) != callback:
                    raise TypeError(f"{callback.name} does not match its declared callback signature")
                continue
            parameters = tuple(inspect.signature(descriptor).parameters.values())
            if len(parameters) != 1 or parameters[0].kind not in (
                inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD
            ):
                raise TypeError(f"{callback.name} must have exactly one self parameter")

        existing = _registered.get(self.class_id)
        if existing is not None:
            if existing[:2] != (self, python_type):
                raise SVXInheritanceError(f"conflicting callback companion for {self.class_id}")

        class CompanionFactory:
            @classmethod
            def __svx_create_from_sv__(cls, object_id: int) -> object:
                # Binding precedes initialization, just as generated mirrors do.
                with blocking_operations_disallowed("constructing an SV callback companion"):
                    instance = python_type.__new__(python_type)
                    if self.services or self.typed_services:
                        instance._svx__callback_service_endpoint = self, object_id
                    inheritance.bind_instance(object_id, instance)
                    try:
                        python_type.__init__(instance)
                    except BaseException:
                        inheritance.unbind_instance(object_id)
                        if self.services or self.typed_services:
                            del instance._svx__callback_service_endpoint
                        raise
                return instance

        inheritance.register_constructor(self.class_id, ())
        record_owner = _typed_record_owner(self.callbacks)
        inheritance.register_contract({
            f"{self.class_id}#{item.name}": (
                {**inheritance._contract_data(item._method(self.class_id)),
                 "record_method_id": f"{record_owner}#{item.name}"} if item._signature else {
                "parameters": (), "request": (), "response": (), "timing": item.timing
            })
            for item in self.callbacks
        })
        if self.services:
            inheritance.register_contract({
                f"{self.class_id}#@service:{name}": {
                    "parameters": (), "request": (), "response": (), "timing": "function"
                } for name in self.services
            })
        if self.typed_services:
            owner = _typed_service_owner(self)
            inheritance.register_contract({
                f"{self.class_id}#@service:{item.name}": {
                    **inheritance._contract_data(item._method(self.class_id)),
                    "record_method_id": f"{owner}#{item.name}",
                } for item in self.typed_services
            })
        factory = existing[2] if existing is not None else CompanionFactory
        inheritance.register_python_subclass(self.class_id, factory)
        _registered[self.class_id] = (self, python_type, factory)

    @property
    def profile_id(self) -> str:
        """Stable matching key for the ordered callback and service shapes."""
        return _shape_digest([item.shape() for item in self.callbacks], self._service_shape())

    def render_sv(self, class_name: str, *, service_interface: str | None = None) -> str:
        """Render one adapter class inside the consumer's chosen SV package.

        The package must import svx_pkg and, for typed callbacks, svtypes_pkg.
        Instantiate this class from an SV function, optionally selecting a
        registered class ID with the same callback shape. The companion remains
        alive until SVX shutdown; this API does not own the host lifecycle.
        """
        if not _IDENT.fullmatch(class_name):
            raise ValueError(f"invalid SV callback adapter name: {class_name!r}")
        service_shape = self._service_shape()
        if service_interface is not None and (not service_shape or not all(
                _IDENT.fullmatch(part) for part in service_interface.split('::'))):
            raise ValueError("invalid existing SV service provider interface")
        quote = json.dumps
        selector = _CONSTRUCTOR_PREFIX + json.dumps({
            'class_id': '%s',
            'callbacks': [item.shape() for item in self.callbacks],
            **({'services': service_shape} if service_shape else {}),
        }, separators=(',', ':'))
        provider = service_interface or class_name + '_services'
        service_declarations = []
        if service_shape and service_interface is None:
            service_declarations = [f'interface class {provider};',
                *(f'  pure virtual function bit {name}(output string error);' for name in self.services),
                *(item._render_service_prototype() for item in self.typed_services),
                'endclass']
        interfaces = 'svx_dispatchable' + (', svx_function_dispatchable' if service_shape else '')
        arguments = f', {provider} services = null' if service_shape else ''
        records, typed_methods = _render_typed_methods(self.callbacks, class_name)
        service_records, service_dispatch = _render_typed_services(self, class_name)
        lines = [
            "// Generated by svx.callbacks.CallbackAdapter. Do not edit.",
            *records,
            *service_records,
            *service_declarations,
            f"class {class_name} implements {interfaces};",
            "  local longint unsigned _svx__object_id;",
            "  local string _svx__class_id;",
            *([f'  local {provider} _svx__services;'] if service_shape else []),
            f"  function new(string python_class_id = {quote(self.class_id)}{arguments});",
            "    chandle request;",
            "    string error;",
            "    byte unsigned bytes[$];",
            "    string constructor_id;",
            "    _svx__class_id = python_class_id;",
            *(["    _svx__services = services;"] if service_shape else []),
            f"    constructor_id = $sformatf({quote(selector)}, _svx__class_id);",
            "    _svx__object_id = svx_inheritance_registry::allocate_object_id();",
            "    svx_inheritance_registry::register_object(_svx__object_id, this);",
            '    request = svx_payload_from_byte_queue(bytes, "svx-inheritance", "", "application/x-svx-inheritance");',
            "    if (!svx_inheritance_create_python_function(constructor_id, _svx__object_id, request, error)) begin",
            "      svx_payload_destroy(request);",
            "      svx_inheritance_registry::unbind(_svx__object_id);",
            '      $fatal(2, "SVX callback construction %s failed: %s", _svx__class_id, error);',
            "    end",
            "    svx_payload_destroy(request);",
            "  endfunction",
            "  virtual task _svx__sv_invoke(string method_id, input chandle request, output bit ok, output chandle response, output string error);",
            "    ok = 0; response = null;",
            '    error = {"callback-only adapter has no Python-to-SV methods: ", method_id};',
            "  endtask",
        ]
        if service_shape:
            lines.extend([
                "  virtual function void _svx__sv_invoke_function(string method_id, input chandle request,",
                "      output bit ok, output chandle response, output string error);",
                *(["    byte unsigned empty_bytes[$];"] if self.services else []),
                *(["    byte unsigned bytes[$];", "    int offset;"] if self.typed_services else []),
                '    ok = 0; response = null; error = "";',
                *([] if self.typed_services else [
                    '    if (request == null || svx_payload_size(request) != 0) begin',
                    '      error = "native callback services do not take arguments"; return;',
                    '    end',
                ]),
                '    if (_svx__services == null) begin',
                '      error = "native callback service provider is not bound"; return;',
                '    end',
            ])
            for name in self.services:
                lines.extend([
                    f'    if (method_id == {{_svx__class_id, {quote("#@service:" + name)}}}) begin',
                    *([
                        '      if (request == null || svx_payload_size(request) != 0) begin',
                        '        error = "native callback service does not take arguments"; return;',
                        '      end',
                    ] if self.typed_services else []),
                    f'      ok = _svx__services.{name}(error);',
                    '      if (ok) response = svx_payload_from_byte_queue(empty_bytes, "svx-inheritance", "", "application/x-svx-inheritance");',
                    '      return;',
                    '    end',
                ])
            lines.extend(service_dispatch)
            lines.extend(['    error = {"unknown native callback service: ", method_id};', '  endfunction'])
        for callback in self.callbacks:
            if callback._signature:
                lines.extend(typed_methods[callback.name])
                continue
            function = callback.timing == "function"
            lines.extend([
                f"  {'function void' if function else 'task'} {callback.name}();",
                "    bit ok; chandle request; chandle response; string error;",
                "    byte unsigned bytes[$];",
                '    request = svx_payload_from_byte_queue(bytes, "svx-inheritance", "", "application/x-svx-inheritance");',
            ])
            method_id = '{_svx__class_id, ' + quote('#' + callback.name) + '}'
            if function:
                lines.append(f"    response = svx_inheritance_call_python_function(_svx__object_id, {method_id}, request, ok, error);")
            else:
                lines.append(f"    svx_inheritance_call_python(_svx__object_id, {method_id}, request, ok, response, error);")
            lines.extend([
                "    svx_payload_destroy(request);",
                "    if (response != null) svx_payload_destroy(response);",
                f'    if (!ok) $fatal(2, "SVX callback %s#{callback.name} failed: %s", _svx__class_id, error);',
                f"  {'endfunction' if function else 'endtask'}",
            ])
        return "\n".join([*lines, "endclass", ""])


def _shape_digest(*shape):
    return hashlib.sha256(json.dumps(shape, separators=(',', ':')).encode()).hexdigest()


def _typed_record_owner(callbacks):
    # The compiled endpoint and its runtime-selected companion share a wire identity.
    return f"py://svx/callback/profile_{_shape_digest([item.shape() for item in callbacks])}"


def _typed_service_owner(adapter):
    return f"py://svx/service/profile_{adapter.profile_id}"


def _render_typed_services(adapter, class_name):
    if not adapter.typed_services:
        return (), ()
    from .inheritance import _emit_sv_dispatch_case

    def render(method):
        lines = _emit_sv_dispatch_case(method, 'this._svx__services.', initialize_payload=True)
        selector = json.dumps('#@service:' + method.name)
        return [f'    if (method_id == {{_svx__class_id, {selector}}}) begin',
                *lines[1:-1], '      return;', '    end']

    records, bodies = _render_typed_contracts(adapter.typed_services, class_name,
                                               _typed_service_owner(adapter), render)
    return records, [line for body in bodies.values() for line in body]


def _render_typed_methods(callbacks, class_name):
    from .inheritance import _emit_sv_outbound_method

    return _render_typed_contracts(callbacks, class_name, _typed_record_owner(callbacks),
        lambda method: _emit_sv_outbound_method(
            method, receiver_expression='this._svx__object_id',
            callback_expression='{this._svx__class_id, ' + json.dumps('#' + method.name) + '}'))


def _render_typed_contracts(callbacks, class_name, key, emit_body):
    typed = tuple(item for item in callbacks if item._signature)
    if not typed:
        return (), {}
    from .inheritance import (ForeignClass, Manifest,
        _manifest_sv_record_types, _manifest_sv_collection_typedefs)
    from .generated_names import with_sv_names
    from .owner_records import render_call_record, with_local_call_records

    methods = tuple(item._method(key) for item in typed)
    owner = ForeignClass(key, 'python', class_name, methods, None)
    manifest = Manifest('', '', 2, (), (owner,))

    @with_sv_names
    @with_local_call_records
    def render(manifest):
        records = [*_manifest_sv_collection_typedefs(manifest),
                   *(render_call_record(record) for record in _manifest_sv_record_types(manifest))]
        bodies = {method.name: emit_body(method) for method in methods}
        return records, bodies

    return render(manifest)


_registered: dict[str, tuple[CallbackAdapter, type, type]] = {}

__all__ = ["Callback", "CallbackAdapter"]
