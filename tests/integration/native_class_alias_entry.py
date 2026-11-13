import svx
from svx_mirror.native_alias_pkg import UnsignedFactory, SignedFactory


class CustomFactory(UnsignedFactory):
    def get_type_name(self):
        return 'custom:' + super().get_type_name()


@svx.export(name='native_class_alias.run')
def run():
    for cls, name, limit, mask in ((UnsignedFactory, 'unsigned', 65535, 255),
                                   (SignedFactory, 'signed', -3, 15),
                                   (CustomFactory, 'custom:unsigned', 65535, 255)):
        obj = cls(23)
        assert obj.get_type_name() == name and obj.constructor_name.value == name
        assert obj.get_limit() == limit and obj.seed.value == 23
        obj.value.value = mask
        assert obj.value.value == mask
        svx.close_instance(obj)
    svx.display('NATIVE_CLASS_ALIAS_PYTHON_PASS')
