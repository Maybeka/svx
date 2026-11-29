import svtypes
import svx
from svx_mirror.const_ref_boundary_pkg import Reader


class Override(Reader):
    def forward(self, count: svtypes.Ref[svtypes.Int]):
        if svx.plusargs.FORWARD == 'CONST':
            return self.read_const(count)
        try:
            if svx.plusargs.FORWARD == 'READ':
                return self.read_writable(count)
            return self.change_writable(count)
        except BaseException as error:
            print(f'CONST_REF_FORWARD_CAUGHT {type(error).__name__}: {error}', flush=True)
            return count.value

    def inspect(self, count: svtypes.Ref[svtypes.Int]):
        if svx.plusargs.SCOPE is not None:
            if not hasattr(self, 'snapshot'):
                self.snapshot = count.value
                self.saved = count
                print('CONST_REF_NAME_SAVED', flush=True)
            else:
                try:
                    stale = self.saved.value
                except svtypes.CheckedAccessError:
                    print('CONST_REF_OLD_ACCESS_REJECTED', flush=True)
                else:
                    raise AssertionError(f'old formal unexpectedly read {stale}')
                assert self.snapshot == 17
            return count.value
        if svx.plusargs.FORWARD is not None:
            return self.forward(count)
        if svx.plusargs.TRY_WRITE is not None:
            try:
                count.value = 99
            except BaseException:
                print('CONST_REF_WRITE_CAUGHT', flush=True)
        return count.value

    def inspect_later(self, count: svtypes.Ref[svtypes.Int], observed: svtypes.Output[svtypes.Int]):
        svx.delay(1)
        if svx.plusargs.FORWARD is not None:
            observed.value = self.forward(count)
            return
        if svx.plusargs.TRY_WRITE is not None:
            try:
                count.value += 1
            except BaseException:
                print('CONST_REF_WRITE_CAUGHT', flush=True)
        observed.value = count.value


@svx.export(name='const-ref.create')
def create():
    svx.set_exception_policy(svx.REPORT)
    svx.publish_object('reader', Override())
