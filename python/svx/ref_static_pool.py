"""Artifact-local typed templates for existing static native Ref stages."""
from dataclasses import dataclass
import re

from .generated_names import name_for


_TYPE = re.compile(r'\b_svx__T(\d+)\b')
_NEXT = '_svx__next_static_ref'
_NAME_ARGUMENT = re.compile(r'\b_svx__T(\d+)\b|' + re.escape(_NEXT))


def _name_plan(text):
    """Compile only renderer-owned placeholders, not SystemVerilog syntax."""
    parts, start = [], 0
    for match in _NAME_ARGUMENT.finditer(text):
        parts.extend((text[start:match.start()], int(match[1]) if match[1] is not None else -1))
        start = match.end()
    if not parts and '_svx__STATIC_REF_CALL_' not in text:
        return text
    return (*parts, text[start:])


class TypeArguments:
    """Lexical macro arguments for native types and exact diagnostic literals."""

    def __init__(self):
        self.actuals = []
        self.indices = {}

    def __call__(self, native):
        if native not in self.indices:
            self.indices[native] = len(self.actuals)
            self.actuals.append(native)
        return f'_svx__T{self.indices[native]}'


@dataclass(eq=False)
class StaticBinding:
    name: str
    kind: str
    ending: str
    formals: str
    body: tuple[str, ...]
    actuals: tuple[str, ...]
    next_binding: 'StaticBinding | None'
    profile: tuple | None
    marker: str

    def reference(self):
        return self.name


class StaticBindingPool:
    def __init__(self, owner):
        self.owner = owner
        self.nodes = []
        self.references = {}
        self.instances = {}
        self.profiles = {}
        self.templates = {}
        self.name_plans = {}

    def terminal(self, name, kind, ending, formals, body):
        return self._add(name, kind, ending, formals, body, (), None, None)

    def stage(self, label, kind, ending, formals, body, types, next_reference, *, shared_prefix=''):
        next_binding = self.references[next_reference]
        profile = kind, ending, formals, tuple(body)
        key = profile, tuple(types.actuals), next_binding
        previous = self.instances.get(key)
        if previous is not None:
            return previous, False
        plans = self.name_plans.get(profile)
        if plans is None and profile not in self.profiles:
            # A unique template has no formatting work to reuse.
            def direct(text):
                return self.resolve(_TYPE.sub(lambda match: types.actuals[int(match[1])], text)
                                    .replace(_NEXT, next_binding.name))
            concrete = tuple(direct(text) for text in (formals, *body))
        else:
            if plans is None:
                plans = self.name_plans[profile] = tuple(_name_plan(text) for text in (formals, *body))

            def bind(plan):
                # Preserve the type -> NEXT -> reference substitution pipeline,
                # including marker text in a substituted diagnostic literal.
                return self.resolve(''.join(part if isinstance(part, str) else
                    next_binding.name if part == -1 else types.actuals[part].replace(_NEXT, next_binding.name)
                    for part in plan))

            concrete = tuple(plan if isinstance(plan, str) else bind(plan) for plan in plans)
        native_key = 'static ', kind, concrete[0], concrete[1:]
        naming_key = (('shared_ref_lease_stage', shared_prefix, native_key) if shared_prefix else
                      ('shared_ref_lease_stage', native_key))
        name = name_for(naming_key, label)
        node = self._add(name, kind, ending, formals, body, tuple(types.actuals), next_binding, profile)
        self.instances[key] = node
        self.profiles.setdefault(profile, []).append(node)
        return node, True

    def _add(self, name, kind, ending, formals, body, actuals, next_binding, profile):
        marker = f'_svx__STATIC_REF_CALL_{len(self.nodes)}'
        node = StaticBinding(name, kind, ending, formals, tuple(body), actuals, next_binding, profile, marker)
        self.nodes.append(node)
        self.references[marker] = node
        return node

    def prepare(self):
        for profile, nodes in self.profiles.items():
            if len(nodes) < 2:
                continue
            self.templates[profile] = name_for(('static_ref_template', self.owner, profile),
                                               lambda: 'static_ref_bind_' + str(len(self.templates))).upper()

    def resolve(self, text):
        if '_svx__STATIC_REF_CALL_' not in text:
            return text
        return re.sub(r'\b_svx__STATIC_REF_CALL_\d+\b',
                      lambda match: self.references[match[0]].reference(), text)

    def _concrete(self, node, text):
        text = _TYPE.sub(lambda match: node.actuals[int(match[1])], text)
        if node.next_binding is not None:
            text = text.replace(_NEXT, node.next_binding.reference())
        return self.resolve(text)

    def definitions(self):
        lines = []
        for profile, name in self.templates.items():
            kind, ending, formals, body = profile
            count = len(self.profiles[profile][0].actuals)
            parameters = ', '.join(('NAME', 'NEXT', *(f'T{i}' for i in range(count))))
            render = lambda text: _TYPE.sub(lambda match: f'T{match[1]}', text).replace(_NEXT, 'NEXT')
            implementation = [f'    static {kind} NAME({render(formals)});',
                              *(render(line) for line in body), f'    {ending}']
            lines.extend([f'`define {name}({parameters}) \\',
                          *(line + ' \\' for line in implementation[:-1]), implementation[-1], ''])
        return lines

    def emit(self, node):
        template = self.templates.get(node.profile)
        if template is not None:
            args = ', '.join((node.name, node.next_binding.name, *node.actuals))
            return [f'    `{template}({args})', '']
        formals = self._concrete(node, node.formals)
        body = [self._concrete(node, line) for line in node.body]
        return [f'    static {node.kind} {node.name}({formals});', *body, f'    {node.ending}', '']


def next_call():
    return _NEXT
