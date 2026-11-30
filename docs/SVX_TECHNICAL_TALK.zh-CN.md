# Keep the Clock. Change the Game.

## SVX：保留验证底座，把变化留给 Python

技术分享稿，面向已有 SystemVerilog / UVM 项目的验证工程师。以下按 12 个主题组织
讲述材料，不要求投影片逐节照搬。建议讲述 25 分钟，另留 5 分钟演示与讨论。
演示代码是已有示例的节选，不是省略了构建前提的独立程序。

演示采用“先看效果，再解释机制”的顺序：先展示新增 Python 用例仍由原 `run_test()`
启动，再展示原 SV 对象的方法调用与 Python 覆盖，随后展示检查器的独立测试和真实
monitor 接入。每个效果后给出对应代码、调用路径和可核对的观察点，最后汇总调度
与运行时架构。设计价值由这些行为体现，不以宣传性形容词代替证据。

这不是安装指南，也不重新定义接口。准确的能力边界以
[项目规范](SVX_SPEC.md)、[API 参考](SVX_API_REFERENCE.md)和
[继承契约](CROSS_LANGUAGE_INHERITANCE_LINEAGE.md)为准。

---

## 01｜下一条用例，为什么还要重建整个世界？

**展示**

> 已经跑通的 SV 环境。已经编译好的仿真程序。\
> 现在，只增加一个 Python 用例。\
> 启动方式仍然是：`+UVM_TESTNAME=python_smoke`。

**讲述**

我们先不讨论 Python 比 SystemVerilog 好在哪里。你可能已经有一个验证环境：
driver 知道怎样握手，monitor 知道何时采样，UVM 知道怎样建立层次和运行 phase。
这些不是包袱，而是项目里最不应该轻易推倒的资产。

但下一次需求，也许只是换一组事务、增加一种错误恢复策略，或者把参考模型写得
更容易检查。它没有改变总线协议，为什么修改的成本却经常越过这么多层？

SVX 想做的不是再造一个仿真世界，而是移动这条边界：让需要稳定的时序底座继续
稳定，让变化最频繁的用例、事务和检查策略拥有 Python 的表达方式。

开场这件事不是一个“未来可能”的动画。后面会用 UVMX 展示现有接入方式。
它有明确前提：SV 基类、桥接和 SV 可见数据契约已编译，新用例复用这些接口。
我们减少的是业务变化引起的重建，不是假装接口变化也不需要编译。

**这一页要留下的念头**：我想引入 Python，不等于我想放弃现有验证环境。

---

## 02｜Keep the Clock：只保留一个仿真时间的主人

**展示**

| 留在 SystemVerilog | 适合放进 Python |
|---|---|
| 时钟、复位、接口、时序握手 | 用例、sequence、事务组织 |
| driver、monitor、硬件耦合行为 | 配置、参考模型、检查策略 |
| 仿真事件与进程调度 | 场景组合与数据处理 |

```python
def scenario():
    configure()
    svx.delay(10, "ns")
    check_result()
```

**讲述**

这里最重要的不是少写一个 `await`，而是没有第二个需要和仿真器对表的用户调度模型。
`svx.delay` 不是操作系统睡眠；它请求 SV 服务，由仿真器推进时间，再回到同一段
Python 调用。用户写普通的 `def`，但时间仍然属于 SV。

并行场景也遵循这个规则。`svx.fork_join` 交给仿真器建立并发，而不是让用户创建
Python 线程去操作 DUT。Python 可以负责“接下来做什么”，不负责重新定义
“这一拍什么时候发生”。

这个选择少了一个很诱人的卖点：我们不把所有事情都搬到 Python。它换来的却是
日常调试里更有价值的东西：既有时钟、事件、driver 和 monitor 仍然是原来的依据。
跨过语言边界，不需要再猜一次时间语义。

**讲者注**：代码中的 `configure`、`check_result` 是业务占位名，本页仅演示时序模型。
这不表示可以在普通 Python 线程或模块导入阶段调用仿真 API。

---

## 03｜桥不是手写胶水，而是一条清楚的边界

**展示**

```text
构建时
原工程源码 / filelist / 宏 / include
              ↓ 选择需要暴露的 package、类与成员
          类型与调用契约
              ↓ 生成
     Python Mirror / SV 桥接 / 数据记录

运行时
Python 用例与模型
      ↕ 同步调用、对象身份、参数与返回值
libsvx：嵌入式 CPython、上下文、调用与生命周期
      ↕ DPI 调用                  ↘ 原生 VPI 信号服务
SV 类、时序服务、driver、monitor       层次信号

SvTypes：两侧共用的类型、值编码与外部字段存储契约
```

**讲述**

SVX 的桥分成两件事。生成阶段负责把跨语言接口说清楚：调用哪个类型、哪个方法，
参数是什么，哪些方法可以耗时。运行阶段沿已经建立的桥传递调用，不重新解析工程。

因此，生成代码不是给用户增加的一层手写协议。它把原本需要人工维护的适配工作，
变成可以查看和定位的 Python、SV 源码。方法调用依赖生成的类型化桥接，并不是
用 VPI 在运行时反射任意类方法。VPI 服务承担的是层次信号访问。

SvTypes 则把另一类复杂性集中起来：位宽、四态值、结构和容器不必由每个业务
wrapper 各自解释。SVX 管调用与跨语言对象身份，SvTypes 管类型和值，两者没有各造
一套数据格式。

这里的巧处是把两种变化分开：**接口变化影响桥；桥内的业务变化不必影响接口。**
这也是后面“只改 Python”成立的根本原因，不是绕过了构建检查。

---

## 04｜演示一：这次 SV 虚调用，落在了 Python 里

**展示**

原 SV 环境看到的仍是自己的基类：

```systemverilog
virtual class BaseDriver;
  virtual task drive();
    $fatal(2, "BaseDriver.drive must be overridden by PythonDriver");
  endtask
endclass
```

Python 从生成的同名类型派生：

```python
from svx_mirror.example_driver_pkg import BaseDriver

class PythonDriver(BaseDriver):
    def __init__(self):
        super().__init__()
        self.calls = 0

    def drive(self):
        self.calls += 1
        svx.display("PythonDriver received the SV virtual call")
        svx.delay(2, "ns")
```

Python 创建并显式发布对象；SV 取回基类句柄后，调用点仍是普通 SV：

```python
driver = PythonDriver()
svx.publish_object("example.driver", driver)
```

```systemverilog
BaseDriver driver;
`SVX_GET_OBJECT(example_driver_pkg::BaseDriver, "example.driver", driver)
driver.drive();
```

**讲述**

请注意最后一行。它没有写“调用 Python”，没有传模块名，没有组装请求包。
原 SV 代码仍在做它本来就在做的事：对基类句柄调用虚方法。

Python 构造这个对象时，SVX 创建并绑定对应的真实 SV bridge 对象。它是原基类的
子类，拥有合法的 SV 句柄；暴露的 virtual 方法通过桥回调到 Python override。
所以这是“给已有扩展点换一个实现”，不是要求原环境重新学习另一套调用方式。

演示中，SV 在调用前后测量时间，必须恰好增加 2ns。这个观察同时说明两件事：
动态分派确实到达了 Python；Python 中的等待确实回到了仿真器。

**演示观察点**：出现 Python 日志，SV 时间差为 2ns，最后出现
`CROSS_LANGUAGE_INHERITANCE_PASS`。缺少任何一项，都不能只凭“打印了 Python”宣称成功。

**接口状态**：本例的 `publish_object` / `SVX_GET_OBJECT` 是已实现的实验性显式交接
接口，不转移对象所有权；不能把演示成功理解为这组 API 已纳入稳定接口。

来源：[Python 实现](../examples/cross_language_inheritance/python_checks.py)、
[SV 调用与断言](../examples/cross_language_inheritance/tb.sv)、
[完整前置条件](../examples/cross_language_inheritance/README.zh-CN.md)。

---

## 05｜它精妙的地方：对象没有被翻译成两份状态

**展示**

```text
SV 基类 A                         Python 子类 B
   ↑                                  ↑
生成的 SV bridge  ← 同一配对身份 →  生成的 Python A 视图

SV 虚调用       → Python override
Python super()  → SV 基类实现
字段访问        → 该实例实际拥有的存储
```

**讲述**

“镜像”很容易让人误以为：SV 有一份对象，Python 再复制一份，之后靠同步保持一致。
SVX 的设计不是这样。两侧确实有配对的运行时对象，但逻辑上是在访问同一个跨语言
实例；每个字段有确定的实际存储位置，不是两份可独立修改的业务副本。

直接构造 Python 子类 B 时，SV 基类 A 的状态留在 SV；B 自己的 Python 状态留在
Python。只有后续 SV 派生确实需要投影某些 Python 字段时，才按具体 target 的契约
决定驻留。不能因为工程里出现过一个 SV 子类，就把所有 Python 实例的字段搬进 SV。

`super()` 也不是一段手工绕路的字符串调用。已生成的基类入口明确知道要回到哪一层
SV 实现，而不是再做一次 virtual 回调把自己绕回来。原 SV 非 virtual 方法仍按
它的静态分派语义处理，不会被包装成一种并不存在的可重载能力。

用户因此可以只替换策略，同时保留已经验证的行为。例如下页真实 UART 场景中，
Python 先记录期望，再调用 `super().send_tx_byte(data)`，真正的发送仍由原 SV 完成。

**这一页的结论**：跨语言的价值不是复制一个世界，而是让原世界的扩展点变得可用。

更完整的构造、分派与驻留规则见[跨语言继承契约](CROSS_LANGUAGE_INHERITANCE_LINEAGE.md)。

---

## 06｜事务跨界，时钟不过桥

**展示**

Register Lab 中的真实调用节选：

```python
bus = svx.reqrsp_channel("lab.bus", RegisterRequest, RegisterResponse)
monitor = svx.mon_channel("lab.bus.mon", RegisterObservation)

response = bus.request(item)
assert response.tag.value == item.tag.value

observed = monitor.get()
```

```text
Python 场景 → 类型化请求 → SV driver → DUT
Python 模型 ← 独立观察   ← SV monitor ← DUT
```

**讲述**

我们不必把“Python 能控制仿真”理解成“Python 每一拍都要读取所有信号”。
请求进入 SV driver，由 driver 完成总线动作；monitor 从真实接口观察发生的事情，
再把事务交给 Python 检查。

这同时解决了效率和检查可信度的问题。边界选择在事务层，避免为了一个数据包
把每个采样点都变成跨语言调用；检查器收到的是独立观察，而不是把发送函数的
返回值当作 DUT 已正确工作的证明。

SvTypes 让请求、响应和观察拥有明确的数据契约。对于原生 SV 类 handle，传递的
是受类型约束的对象引用，而不是偷偷把整个 SV 对象序列化成一份 Python 副本。
“传值”与“指向同一对象”各自有清晰的含义。

用起来舒服的地方是：场景、模型和对比可以写在同一个熟悉的 Python 工作流里；
同时，最靠近硬件、最依赖时序的部分完全不需要被重写。

**讲者注**：完整示例用独立的 producer / observer 并发运行，并核对事务与观察数。
上面仅摘录接口，不把两行读取当作完整 scoreboard。

来源：[场景与检查器](../examples/register_lab/scenarios.py)、
[唯一事务声明](../examples/register_lab/models.py)、
[Register Lab 项目](../examples/register_lab/README.zh-CN.md)。

---

## 07｜演示二：不改 driver，也能问 DUT 一个尖锐的问题

**展示**

已声明并完成层次校验的 `read_data` 信号：

```python
@svx.test
def corrupt_read():
    read_data.force(LogicValue(32, 0))
    try:
        check_bus()
    finally:
        read_data.release()
    raise AssertionError("fault injection unexpectedly passed")
```

**讲述**

现在换一个问题：如果读回数据被破坏，你的检查器真的会报警吗？
很多环境拥有一套看起来很完整的 scoreboard，却很少主动验证它是否能检出错误。

这段用例不重写 driver，也不在 DUT 里插入调试分支。它临时 force 一个已声明的
信号，运行原检查流程，然后释放。漂亮的结果不是一片绿色，而是检查器在正确的
位置报告预期的数据不匹配。若它一路通过，最后那行断言反而告诉我们：验证系统
没有发挥应有作用。

这就是层次访问在 SVX 中的位置：小范围、临时观察或故障注入。它不是让 Python
接管高频采样的理由。控制信号可以按需要订阅变化；大规模逐样点工作继续留在 SV。

**演示观察点**：期待指定的 `REGISTER_LAB_MISMATCH`，而不是超时或任意异常。
这是一项故意失败的负向用例，不能把任何失败都算作“检错成功”。

来源：[故障注入代码](../examples/register_lab/scenarios.py)、
[信号声明](../examples/register_lab/signals.py)、
[正负向验收说明](../examples/register_lab/README.zh-CN.md)。

---

## 08｜演示三：不是选 Python 或 SV，而是今天先搬哪一半

**展示**

OpenTitan UART 接入中的两个关键片段：

```python
def send_tx_byte(self, data):
    self.model.sent("TX", data)
    super().send_tx_byte(data)
```

```python
def process_tx(self):
    if self.mode == "mixed":
        super().process_tx()
        return
    for value in self.tx_pattern():
        self.send_tx_byte(signed_byte(value))
        svx.delay(1, "us")
        self.spinwait_txidle()
```

| 同一环境中的模式 | 谁组织场景 | 谁执行硬件动作 |
|---|---|---|
| 原 SV 用例 | 原 SV | 原 SV 基础设施 |
| 混合模式 | SV 保留 TX 场景，Python 接管 RX 等选定部分 | 原 driver / agent 等服务 |
| Python 主导模式 | Python 组织 TX / RX，并负责所选模型与检查 | 仍使用 SV 时序服务与独立 monitor |

**讲述**

这里 `super()` 的意义很具体：先记下“我期望发送什么”，再让原来的 SV 实现负责
“怎样发送”。没有为了记录一次期望，就复制一遍协议驱动代码。

迁移也不需要一次做完。在混合模式里，TX 场景继续用原 SV，RX 场景迁到 Python；
两者在同一环境里并发执行。等团队对这条路径有把握，再把更多上层逻辑移过去。
回退时也不必恢复另一套工程，原 SV 用例仍然能运行。

这个项目还检查了真正的 SV 事务对象：反复获取同一个 item 时，身份必须相同；
修改对象内容后，身份也不能变。独立 monitor 的观察进入 Python 模型，数据损坏、
丢失和乱序必须被检出。这样验证的是完整闭环，不是两种语言互相打印一句 hello。

已有验收记录包含三个 seed 的混合与 Python 主导模式，以及每个 seed 各 512 TX、
512 RX、512 次读回的全字节扩展。它证明这些具体迁移场景成立，**不代表整个上游
scoreboard、覆盖率模型或全部 UVM 声明都已迁到 Python**。

来源：[实际 Python 子类](../examples/opentitan_uart/uart_migration.py)、
[Python 模型](../examples/opentitan_uart/model.py)、
[独立验收记录与范围](../examples/opentitan_uart/RESULTS.zh-CN.md)。

---

## 09｜UVMX：One Factory. No Second Universe.

**展示：本页独立讲清 UVMX 的思路**

```systemverilog
initial begin
  uvmx_pkg::uvmx_init("my_tests");
  uvm_pkg::run_test();
end
```

```python
from uvmx import Test, uvm_test

@uvm_test(canonical_id="py://verification/SmokeTest",
          factory_name="python_smoke")
class SmokeTest(Test):
    def run_phase(self):
        svx.delay(2, "ns")
        svx.display("UVMX_MINIMAL_PASS")
```

```text
uvmx_init：导入 Python 用例 → 将名称注册到原 UVM factory
run_test：原生选择与创建 → 可复用 SV Test bridge → Python phase

同一个仿真程序：+UVM_TESTNAME=python_smoke
                +UVM_TESTNAME=legacy_sv_test
```

**讲述**

UVMX 的精髓，不是另写一个长得像 UVM 的 Python 框架，而是让 Python 用例成为
原 UVM 启动流程的参与者。`run_test()` 仍是原生 task，factory 仍是原来的 factory。

初始化先导入入口模块及其导入的用例，把名称全部登记，再进入 `run_test()`。
选中 Python 用例后，可复用的 SV bridge 接住 UVM 生命周期，通过 SVX 回调执行
Python phase，并衔接 objection；不是每增加一个 Python 用例就生成一个 SV 类。

现场最有说服力的操作是：固定仿真二进制，先运行已有 Python 用例；只在 Python
里新增并导入另一个已声明用例，用新的 `+UVM_TESTNAME` 再启动；最后运行原 SV
用例。编译器一次也不再启动。这不是运行中热加载，而是同一个程序的多次启动。

这项体验成立的前提，是复用已编译的基类和数据契约。UVMX 当前仍在
`incubator/uvmx`，未作为完整 UVM API 映射或 SVX 安装包的一部分发布。默认
`uvm_test` 路径不需要基类生成器；自定义基类和新接口仍有各自的构建要求。

**这一页的结论**：Python 用例不应该成为原验证流程的“另一种启动模式”。

来源：[最小用例](../incubator/uvmx/examples/minimal_test/my_tests.py)、
[对等启动与新增用例演示](../incubator/uvmx/examples/peer_test_selection/README.zh-CN.md)、
[当前支持范围](UVMX_GETTING_STARTED.zh-CN.md)。

---

## 10｜Change the Game：让“再试一种”变得便宜

**展示**

| 今天想改什么 | 已有接口不变时的迭代方式 |
|---|---|
| 事务取值、场景顺序、参考算法 | 修改 Python，再运行仿真 |
| Python override 的实现 | 修改 Python，再运行仿真 |
| 新增复用已有基类的 UVMX 用例 | 增加并导入 Python 声明，用原 `run_test()` 选择 |
| 新的跨语言方法、SV 可见类型或基类 | 更新生成物并重新编译相关 SV |

**讲述**

真正让人愿意一直用下去的，往往不是第一次演示里的惊喜，而是第二天处理一个
普通需求时，不必重新思考基础设施。

改模式数据，不改 driver；补一个检查策略，不复制协议；新增一个 Python 用例，
不新增一套启动脚本。复杂性没有神奇消失，而是被收在它应该待的位置：明确的
类型契约、生成的桥接和受控运行时。

工程接入也遵循同样的想法。现有 filelist、宏和 include 路径可以作为发现输入，
不要求用户为导出再维护一个平行工程。Python 侧的公开类型按
`svx_mirror.<sv_package>.<Class>` 组织，让原 package 的结构仍然可辨认。

这不是“保证每个项目快多少倍”的性能口号。它是把变化放到更合适的一侧，减少
不必要的重建与重复劳动。我们希望工程师愿意多试一种场景，是因为这次尝试真的
只需要改场景，而不是先修一圈胶水。

来源：[构建输入复用](SVX_BUILD_INPUTS.md)、[生成与刷新边界](SVX_GENERATION_WORKFLOW.md)。

---

## 11｜一个值得依赖的桥，也要说清它不承诺什么

**展示**

| 可以依赖的设计取向 | 不能据此推断的能力 |
|---|---|
| SV 掌握仿真时序 | 任意 Python 线程都能操作仿真器 |
| 显式接口、生成式类映射 | 任意未声明类型都能在运行时自动反射 |
| 类型化事务与对象身份 | 所有对象与变量都以零复制方式跨语言共享 |
| Python 业务可独立迭代 | 改变 SV 可见接口后仍无需重编译 |
| UVMX 复用 UVM factory / phase 接入 | 已经完整映射全部 UVM API |

**讲述**

我不想用“无缝”两个字，把所有重要边界藏起来。类映射要有明确接口；高频驱动和
采样留在 SV；跨语言调用仍有编码、分派和上下文切换的成本。

双向 Ref 已实现并实测：支持范围内的实际变量槽保留读写、别名和生命周期语义。
Ref API 仍属实验性。SV 动态容器元素默认不允许作 Ref；显式启用后，用户必须在
借用期间保持路径稳定。这不等于支持任意动态元素组合或借用期间的容器结构变更。

同样，公开事务对象的 handle，不等于允许用户保存任意底层地址；异常、取消和
关闭也必须走既定生命周期。准确说明这些边界，不是降低工具价值，而是让使用者
知道：哪一条路径现在就可以接入，哪一条仍需等待或专项验证。

我们追求的不是在架构图上让所有箭头都存在，而是让用户真正使用到的箭头可靠。

当前实验范围以 [Ref API 说明](SVX_API_REFERENCE.md#experimental-python-api)为准；
部署资格以[发布与兼容契约](RELEASE.md)为准，不以本分享稿替代。

---

## 12｜保留你已经相信的，让变化发生在你最想改变的地方

**展示**

> 一个时序主人。\
> 一份清楚的数据契约。\
> 同一个环境里的两种语言。\
> 下一次尝试，不必从重写开始。

**讲述**

回到开头的问题：下一条用例，为什么还要重建整个世界？

SVX 的回答不是“把 SV 全部换掉”。恰恰相反，它希望你继续使用已经相信的 driver、
monitor 和仿真器时序，在它们之上，把测试想法更直接地表达出来。

如果你现在只有一段难维护的检查逻辑，可以从那一段开始；如果你希望让 Python
接管事务与用例层，也可以沿同一套接口继续走。通过类映射进入原扩展点，通过
事务通道连接原服务，通过 UVMX 回到原 factory，不必为每一步建立另一套环境。

最好的跨语言工具，不是让你在每次调用时都感受到跨语言技术的存在。
而是当问题变了，你能把精力用在新问题上。

**Keep the Clock. Change the Game.**

---

## 演示与证据索引

以下是讲者准备材料，不增加新的接口约定。完整前置条件、构建步骤和实际验收范围
以对应项目文档为准。日志文字是应核对的观察点，不是本稿新执行产生的记录。

| 主讲页 | 开始演示前应准备好 | 现场动作 | 必须核对 |
|---|---|---|---|
| 04：SV 调用 Python override | 已生成并编译的[跨语言继承示例](../examples/cross_language_inheritance/README.zh-CN.md) | 从 Python 创建并发布对象，SV 取回后调用 `drive()` | Python 日志、SV 时间差 2ns、`CROSS_LANGUAGE_INHERITANCE_PASS` |
| 07：验证检查器 | 已有[Register Lab](../examples/register_lab/README.zh-CN.md)正常用例通过 | 选择 `corrupt_read` 负向用例 | 指定 mismatch 被检出；任意异常、超时都不算成功 |
| 08：逐步迁移 | 按[UART 教程](../examples/opentitan_uart/README.zh-CN.md)准备的固定上游版本与接入构建 | 分别运行原 SV、混合、Python 主导模式 | 对应模式的事务数、独立观察与读回；范围见[验收记录](../examples/opentitan_uart/RESULTS.zh-CN.md) |
| 09：不重编译新增用例 | 固定的[UVMX 对等启动示例](../incubator/uvmx/examples/peer_test_selection/README.zh-CN.md)二进制与 native 库 | 仅新增并导入 Python 用例，再启动原程序；随后启动原 SV 用例 | 用例注册名确实生效，原 SV 用例仍正常；构建产物未改变 |

现场建议只展开 04 和 09，两者直接对应“原调用点不变”和“原启动流程不变”；
07 可以做一分钟负向控制，08 用已保存的项目验收结果解释工程规模与迁移边界。
不要在分享现场临时更换上游版本或把未跑过的分支当作已验证演示。

## 可预见的三个问题

**“是不是又要维护一套协议？”**\
业务接口仍需明确，但类型和适配由 SvTypes、SVX 生成物承担；不要求每个测试作者
手写 DPI 包装、请求记录或响应解包。生成代码仍是可查看的源码，不是消失的成本。

**“是不是有 Python 就一定更快？”**\
不是。这里优先降低的是业务迭代与维护成本。运行性能取决于跨界粒度、数据规模和
实际负载；逐拍访问不因为换成 Python 就变便宜。事务级边界是有意的设计取舍。

**“是不是必须一次迁移完？”**\
不是。UART 混合模式和 UVMX 对等启动分别展示了业务层、用例入口的渐进接入。
选择一条可验证的边界开始，比先追求全部语言统一更有价值。
