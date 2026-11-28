# 社区暗房试曝光工作纸

Python 3.11 标准库应用。导师通过 JSON HTTP 入口登记、发行、改签和封存。学员在本机浏览器领做、确认曝光和核回原执。格是教学台的整数剂量单位，网页提交的实曝由桌端入账。

## 运行

```sh
python3 -B check_project.py
python3 -B -m issuance.http demo
python3 -B -m issuance.http serve --data-dir ./classroom
```

标准回归入口由运行环境提供。可直接运行 `python3 -B -m unittest discover -s tests -t . -v`。演示启动两端本机 HTTP，通过真实网页表单完成两笔实曝并输出封存 JSON。服务默认监听导师 `127.0.0.1:8765`、桌端 `127.0.0.1:8766`，用 `--mentor-port` 和 `--desk-port` 可改端口。数据目录中的 `mentor.sqlite3` 和 `desk.sqlite3` 分别提交。重开时使用同一个目录。

## 一天的操作

1. 开课时自动补齐 `samples.json` 中缺失的试纸与草稿。已有试纸、草稿修订、发行和实曝保留。
2. 登记试纸的左右区上限，保存草稿。导师试算左底曝和右底曝的累计，分别查看越界区。
3. 发行选中的合格草稿。发行读取固定的冻结版。修改草稿可继续试算其新修订。
4. 学员打开桌端 `/sheet?paper_id=lesson-normal` 领取工作纸。样例需先由导师发行。常态样例底曝左区 5 格、右区补 2 格。
5. 学员通过工作纸依序提交底曝和补光。保留的原表单可复领同参回执。页面提供原回执地址。
6. 导师可改签补光。待核时工作纸保留原配方下尚可执行的底曝选项，也呈现与提案相容的底曝。学员可放弃有冲突的选项。改签正式签出后，补光页使用签出的剂量。底曝仍使用原发行下的底曝规格。
7. 导师封存两笔剂量齐全的试纸。成品记录按提交顺序保存每笔实曝和来源。已封存记录可重开读回。

## 导师 JSON 接口

所有 POST 使用 `Content-Type: application/json`。业务键使用 1–64 个 ASCII 字母、数字、点、下划线或短横线，首位为字母或数字。区名为 `left`、`right`。

| 方法和路径 | 参数及结果 |
| --- | --- |
| `POST /initialize` | `{}`。返回本次补齐的试纸数和草稿数。 |
| `POST /papers` | `paper_id`、`limits`，例如 `{"left":6,"right":6}`。同一试纸上限固定。 |
| `POST /drafts` | `paper_id`、`draft_id`、`base_grids`、`supplement_zone`、`supplement_grids`。返回新草稿修订。 |
| `GET /proof` | `paper_id`、`draft_id`，可选 `revision`。按左、右底曝顺序返回 `choices`，含累计、越界区及是否可行。 |
| `POST /proof` | `paper_id`、登记时的 `limits`、`base_grids`、`supplement_zone`、`supplement_grids`。即时试算。 |
| `POST /publish` | `paper_id`、`draft_id`、`issue_id`，可选 `revision`。有可行组合时返回发行及其冻结版。 |
| `GET /issue` | `issue_id`。返回原发行及其冻结版。 |
| `POST /amend` | `paper_id`、`issue_id`、`amendment_id`、`supplement_zone`、`supplement_grids`。返回 `pending`、`approved` 或 `rejected` 的办理记录。 |
| `GET /amend` | `amendment_id`。读已存状态。 |
| `POST /reconcile` | `amendment_id`。查实并继续办理。同参重新提交 `/amend` 也可续办。 |
| `POST /close` | `paper_id`、`seal_id`。实曝齐全且核验通过后返回封存快照。 |
| `GET /finished` | `seal_id`。读回原快照。 |

例如，启动后可向导师提交 `POST /publish`，正文为 `{"paper_id":"lesson-normal","draft_id":"standard","issue_id":"class-print-1"}`，随后在 `http://127.0.0.1:8766/sheet?paper_id=lesson-normal` 打开工作纸。`lesson-amend` 的样例原配方左区补 2 格，可用于试做右区改签。

## 桌端网页接口

- `GET /sheet?paper_id=…` 领取或续看。已放弃、已曝光、待核和可执行选择分别显示。待核期间补光等待核定。确定拒绝后可按原配置继续。
- `POST /action` 接收网页生成的 URL 编码表单。字段为 `paper_id`、`operation_id`、`action`、`zone`、`source`。动作包括 `base`、`abandon` 和 `supplement`。补光表单绑定其正式出处。
- `GET /receipt?operation_id=…` 读回原执。放弃有独立回执，实曝原执包含区、格数和实际顺序。

错误使用 HTTP 400（输入非法）、404（未知键或未领取）、409（动作、配置或办理冲突）、503（同伴暂不可用）。导师错误正文含 `error` 和 `message`，网页显示相应结果。改签待核及业务拒绝是可查的办理状态。失败的曝光不会写实曝，失败封存不占用封存号。两个本机服务间使用 `/context`、`/desk/review` 和 `/desk/exposures` 交换正式办理上下文和桌端事实。
