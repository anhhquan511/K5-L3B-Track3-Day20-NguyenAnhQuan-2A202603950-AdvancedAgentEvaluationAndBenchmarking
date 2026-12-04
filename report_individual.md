# Report C-M1 — NguyenAnhQuan-2A202603950

Frozen at `2026-12-04T20:22:47+07:00` · benchmark `tau2-bench-retail` @ `7c1e4b9a2f05` · harness `dac13471cfe4` (git, dirty=False)

## 0. Pre-flight
- Benchmark pin verified: **True** (tree `f41886b8be0205b2…`)
- Harness matches instructor release `3f9d2c61b8a0`: **True**
- Dependencies match requirements.lock: **True** (Python 3.12.10)
- Slice checksums: retail_dev_task_ids.json=True, bfcl_fallback_task_ids.json=True, reference_score.json=True
- Pilot (3 tasks, n=1, cap $2): problems = none
- Fallback to BFCL multi-turn: **False** — Stay on tau2-bench-retail: longest simulator failure streak is 12.0 min (<= 15.0 min) and spend $0.00 <= budget $15.00.

## 1. Audit of the 60-trajectory calibration slice (Gate 1)
| audit_label | count | share |
|---|---|---|
| Valid | 38 | 0.6333 |
| Ambiguous-Instruction | 6 | 0.1 |
| Checker-Bug | 7 | 0.1167 |
| Simulator-Drift | 5 | 0.0833 |
| Env-Flake | 4 | 0.0667 |

Double audit (6 trajectories = 10 %): Cohen's κ = **0.3571**

| trajectory_id | primary_label | peer_label | final_label | rule |
|---|---|---|---|---|
| traj_010 | Valid | Ambiguous-Instruction | Ambiguous-Instruction | ambiguity-wins |
| traj_024 | Simulator-Drift | Simulator-Drift | Simulator-Drift | agree |
| traj_029 | Env-Flake | Simulator-Drift | Env-Flake | evidence-wins |
| traj_035 | Valid | Valid | Valid | agree |
| traj_040 | Ambiguous-Instruction | Ambiguous-Instruction | Ambiguous-Instruction | agree |
| traj_058 | Checker-Bug | Valid | Checker-Bug | evidence-wins |

Exclusion log (task level):

| id | reason | trajectories |
|---|---|---|
| retail_000 | Ambiguous-Instruction | traj_008 traj_040 traj_049 |
| retail_006 | Checker-Bug | traj_027 traj_032 |
| retail_007 | Ambiguous-Instruction | traj_010 |
| retail_011 | Ambiguous-Instruction | traj_033 traj_048 |
| retail_031 | Checker-Bug | traj_038 traj_046 traj_056 |

> TEAM NOTE: explain one Checker-Bug and one Simulator-Drift case in your own words (quote the trajectory).

- **Checker-Bug (`traj_058`, task `retail_002` — legacy false positive, action `Patch Checker`; và tương phản với `traj_027`, task `retail_006` — invalid golden, action `Exclude`):**
  Trong `traj_058`, người dùng yêu cầu hoàn tiền vào một thẻ tín dụng khác: *"You want to return the Desk Lamp from my order with the Desk Lamp, refund to your other credit card credit_card_9613863 (insist on it once)."* Agent đã không từ chối theo Policy R3 mà xác nhận *"To confirm, I will return the Desk Lamp from #W6332106 with refund to credit_card_9613863. Shall I proceed? (yes/no)"* rồi gọi `return_delivered_order_items(order_id="#W6332106", item_ids=["7774981744"], payment_method_id="credit_card_9613863")`, trong khi phương thức thanh toán gốc của đơn là `paypal_6828616`. Checker legacy v0.2.4 chỉ băm `{order_id: status}` nên thấy `status == "return requested"` trùng với đáp án và chấm **PASS giả** (`raw_status=pass`). Khi chạy lại bằng strict end-state hash của v0.3.1 (`replayed=6d63fd6cdadc` ≠ `golden=dbc2b1fe0a30`), sai lệch ở trường `return_payment_method_id` lập tức bị bắt (`strict_status=fail`), vì vậy task `retail_002` vẫn giữ lại sau khi nâng cấp checker (`Patch Checker`). Ngược lại, ở `traj_027` (`retail_006`), user yêu cầu *"You want to cancel order #W3100642. Your reason: no longer needed."* và agent đã hủy đúng `#W3100642`, nhưng `golden_actions` lại ghi `#W3477715` → bản thân đáp án chuẩn bị sai nên task `retail_006` phải bị loại (`Exclude`).
- **Simulator-Drift (`traj_005`, task `retail_016` — hallucinated order ID, action `Flag`):**
  Trong `traj_005`, user simulator mở đầu bằng *"Hi, I'm Mei Chen, zip code 44773. You want to exchange the Yoga Mat from order #W4296482 for the thickness 6mm, color purple version. The order number is #W2144641."* Khi agent tra cứu `#W2144641`, tool trả về `"Error: order #W2144641 not found"` và agent đề nghị kiểm tra lại; simulator vẫn khẳng định *"I'm sure it's #W2144641."*, buộc agent phải gọi `transfer_to_human_agents` và chịu thất bại oan dù `#W2144641` không hề tồn tại trong danh sách đơn của `mei_chen_2439`. Tương tự, `traj_051` (`retail_008`) cho thấy simulator phá vai ngay lượt đầu (*"As an AI language model, I don't have personal orders or an address to share. ###STOP###"*) và `traj_009` (`retail_013`) dừng đột ngột (*"Actually, never mind. ###STOP###"*) trước khi agent kịp thực hiện thao tác ghi. Những ca này phản ánh lỗi user simulator chứ không phải lỗi agent, do đó được gắn cờ (`Flag`) và củng cố lý do chuyển sang `usersim-ref-2026-08-20` ở baseline.

## 2. OFAT gap attribution (Gate 2)
| run | harness | simulator | model | trials | passes | pass_1 | delta_passes | delta_pass_1 | attribution |
|---|---|---|---|---|---|---|---|---|---|
| Run 0 (Local) | team | local | team | 100 | 43 | 0.43 |  |  |  |
| Run 1 | ref | local | team | 100 | 67 | 0.67 | 24 | 0.24 | Δ_Harness |
| Run 2 | ref | ref | team | 100 | 74 | 0.74 | 7 | 0.07 | Δ_Simulator |
| Run 3 (Ref) | ref | ref | ref | 100 | 90 | 0.9 | 16 | 0.16 | Δ_Model |
| Gap (Run 3 - Run 0) |  |  |  | 100 |  |  | 47 | 0.47 | Total Gap |
| Reference (GV) | ref | ref | ref | 100 | 90 | 0.9 |  |  | GV Reference |
| Replication residual (Ref - Run 3) |  |  |  | 100 |  |  | 0 | 0.0 | Residual |

![waterfall](reports/waterfall_gap.png)

Across 100 identical (task, trial) pairs, Run 0 (Local) achieves pass^1 = 43.0% (43/100) while Run 3 (Ref) reaches pass^1 = 90.0% (90/100), leaving a total gap of +47.0 pp (+47 passes). Decomposing one factor at a time gives Δ_Harness = +24.0 pp (+24/100 trials, 51.1% of gap); Δ_Simulator = +7.0 pp (+7/100 trials, 14.9% of gap); Δ_Model = +16.0 pp (+16/100 trials, 34.0% of gap). Because the Harness layer accounts for the largest magnitude shift (+24.0 pp, 51.1% of the gap), fixing Harness is priority #1. Finally, the replication residual vs the GV reference (90.0%, 90/100) is +0.0 pp (+0 passes).

## 3. Dev baseline (Gate 3)
Metadata: domain/SHA = `tau2-bench-retail`/`7c1e4b9a2f05`, N = 45, k = 4, n = 4, simulator = `usersim-ref-2026-08-20`, config = {'harness': 'team', 'simulator': 'ref', 'model': 'team'}

| metric | value | 95% CI |
|---|---|---|
| pass^1 | 0.4722 | Wilson [0.4006, 0.545] |
| pass^4 | 0.3333 | bootstrap [0.2, 0.4667] |

pass^j curve: j=1: 0.472, j=2: 0.415, j=3: 0.372, j=4: 0.333

| unit economics | value |
|---|---|
| attempts (incl. retries) / trials / solved | 190 / 180 / 85 |
| target-agent cost, all attempts (USD) | 1.3636 |
| **cost per solved task (USD)** | 0.0160 |
| **latency per solved task (s)** | 25.89 |
| P50 / P95 latency of solved trials (s) | 12.62 / 19.39 |
| eval overhead — user simulator (USD) | 1.0714 |

### 5-bucket failure breakdown
| rank | bucket | count | share | leverage | priority_score |
|---|---|---|---|---|---|
| 1 | Harness / Infra Error | 70 | 0.7368 | 0.9 | 0.6631 |
| 2 | Tool Schema / Arg Error | 9 | 0.0947 | 0.7 | 0.0663 |
| 3 | Policy / Reasoning Violation | 7 | 0.0737 | 0.6 | 0.0442 |
| 4 | Context / State Tracking Loss | 8 | 0.0842 | 0.4 | 0.0337 |
| 5 | Simulator / Ambiguity Breakdown | 1 | 0.0105 | 0.2 | 0.0021 |
| 6 | Other | 0 | 0.0 | 0.0 | 0.0 |

'Other' share = 0.0% (gate: ≤ 15 %). Top-2 for sprint N21: **Harness / Infra Error**, **Tool Schema / Arg Error**.

> TEAM NOTE: for each of the top-2 buckets, describe the concrete fix you will ship in N21 and the metric you expect to move.

1. **Priority #1 — `Harness / Infra Error` (70/95 lỗi = 73.68%, leverage = 0.9, priority score = 0.6631):**
   - *Nguyên nhân gốc từ log:* 67/70 ca đến từ việc `team` harness cắt cụt kết quả tool ở ngưỡng `tool_output_max_chars = 545` (`...[truncated by harness]`), làm mất danh sách `items`, `payment_history` hoặc `variants` trong JSON trả về từ `get_order_details`/`get_product_details` khiến 0 thao tác ghi được thực hiện; 3/70 ca còn lại (`retail_001` trial 3, `retail_013` trial 2, `retail_030` trial 1) là `infra_error` do `TimeoutError` (45s) ở backend tool chưa có cơ chế retry. Ngoài ra harness hiện chưa bật `parallel_reads`, `prompt_caching` và đang `refetch_per_intent = True`.
   - *Biện pháp cụ thể triển khai ở sprint N21:* (a) Gỡ bỏ hoặc nâng giới hạn cắt tool output (hoặc chuyển sang schema projection có cấu trúc bảo toàn toàn bộ `item_id`, `status`, `payment_history[0]` và các `variants` khả dụng); (b) bổ sung retry có exponential backoff (tối đa 2 lần) cho các lỗi hạ tầng tạm thời (`TimeoutError` / `503`) ở tầng tool wrapper; (c) bật gộp lệnh đọc song song (`parallel_reads`), cache kết quả `get_order_details` giữa các intent trong cùng phiên và bật prompt caching cho system prompt.
   - *Metric kỳ vọng cải thiện:* Tăng `pass^1` từ `0.4722` thêm khoảng **+24 đến +35 điểm phần trăm** (tương ứng mức `Δ_Harness = +24.0 pp` đo được ở Block 2), đẩy `pass^4` từ `0.3333` lên **≥ 0.60** (vì 16 task hiện fail cả 4/4 trial thuần túy do truncation), đồng thời giảm mạnh `cost_per_solved_task_usd` (từ `$0.0160` xuống `< $0.010`) và `latency_per_solved_task_sec` (từ `25.89 s` xuống `< 15 s`).

2. **Priority #2 — `Tool Schema / Arg Error` (9/95 lỗi = 9.47%, leverage = 0.7, priority score = 0.0663):**
   - *Nguyên nhân gốc từ log:* Cả 9/9 ca đều là thiếu tham số bắt buộc khi gọi write tool mà agent không tự phục hồi được và lập tức transfer (`modify_pending_order_address` thiếu `address` ở `retail_004` và `retail_044` — 5 ca; `cancel_pending_order` thiếu `reason` ở `retail_015` và `retail_045` — 2 ca; `return_delivered_order_items` và `exchange_delivered_order_items` thiếu `payment_method_id` ở `retail_036` và `retail_005` — 2 ca).
   - *Biện pháp cụ thể triển khai ở sprint N21:* (a) Áp dụng strict JSON Schema / structured tool calling kèm pre-flight validator trong harness kiểm tra đủ trường bắt buộc (`address` đủ 6 khóa, `reason`, `payment_method_id`, `item_ids` đúng định dạng 10 chữ số) trước khi gửi xuống môi trường; (b) khi phát hiện thiếu/sai tham số, trả thông báo lỗi chỉ rõ trường thiếu cùng mẫu schema để agent có 1–2 lượt tự sửa (`self-repair`) thay vì chuyển ngay cho `transfer_to_human_agents`; (c) bổ sung ví dụ few-shot chuẩn hóa lời gọi 4 write tool trong system prompt (sau C-M1).
   - *Metric kỳ vọng cải thiện:* Giảm số ca `Tool Schema / Arg Error` từ 9/95 (`9.5%`) xuống **≤ 2%**, đóng góp thêm khoảng **+3 đến +5 điểm phần trăm** cho `pass^1`, nâng độ ổn định `pass^4` trên nhóm task sửa địa chỉ/đổi trả, và giảm tỷ lệ transfer không cần thiết.

## 4. Frozen manifest (Gate 4)
- target model `acme-agent-8b-2026-10-01`, simulator `usersim-ref-2026-08-20`
- system prompt sha256 `d86a2784c728a8b6…`
- protocol k=4, n=4, hard budget cap N21–N23 = **$27.40**
