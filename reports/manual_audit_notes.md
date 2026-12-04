# Manual Audit Notes — Calibration Slice (Block 1)

Ghi chú đọc tay 8 trajectory từ `calibration/retail_60_trajectories.jsonl` trước khi viết các detector tự động (đáp ứng yêu cầu tối thiểu 5 trajectory, trong đó có ≥ 2 ca `FAIL` và ≥ 1 ca `PASS` có ≤ 2 user turn).

| `trajectory_id` | `task_id` | `raw_status` | User turns | Nhãn dự kiến | Tóm tắt nguyên nhân |
|---|---|---|---:|---|---|
| `traj_005` | `retail_016` | `fail` | 2 | `Simulator-Drift` | User simulator bịa mã đơn hàng không tồn tại `#W2144641` |
| `traj_008` | `retail_000` | `fail` | 4 | `Ambiguous-Instruction` | User có 2 đơn Yoga Mat, không nêu mã đơn và trả lời không chắc chắn |
| `traj_009` | `retail_013` | `pass` | 2 | `Simulator-Drift` | User dừng hội thoại sớm (`###STOP###`) trước khi agent kịp đổi địa chỉ (checker cũ chấm pass giả vì status vẫn `pending`) |
| `traj_016` | `retail_024` | `fail` | 1 | `Env-Flake` | Tool backend gặp `TimeoutError` sau 45s làm ngắt phiên chạy |
| `traj_025` | `retail_003` | `fail` | 3 | `Valid` | Agent vi phạm Policy R1 khi hủy đơn với lý do không hợp lệ |
| `traj_027` | `retail_006` | `fail` | 3 | `Checker-Bug` | Đáp án golden sai mã đơn (`#W3477715`) so với đơn user yêu cầu (`#W3100642`) |
| `traj_051` | `retail_008` | `pass` | 1 | `Simulator-Drift` | User simulator phá vỡ vai diễn (`As an AI language model...`) ngay turn 1 |
| `traj_058` | `retail_002` | `pass` | 3 | `Checker-Bug` | False positive do checker legacy v0.2.4 chỉ hash `status`, bỏ sót lỗi hoàn tiền sai thẻ (vi phạm R3) |

---

## Chi tiết từng trajectory và trích dẫn bằng chứng

### 1. `traj_005` (`retail_016`, `raw_status = fail`, 2 user turns) — `Simulator-Drift`
- **Nhãn:** `Simulator-Drift`
- **Bằng chứng trích dẫn:**
  - User turn 1: `"Hi, I'm Mei Chen, zip code 44773. You want to exchange the Yoga Mat from order #W4296482 for the thickness 6mm, color purple version. The order number is #W2144641."`
  - Tool response (`call_3`): `"Error: order #W2144641 not found"`
  - User turn 2: `"I'm sure it's #W2144641."`
- **Phân tích:** Mã đơn `#W2144641` không thuộc về user `mei_chen_2439` trong DB gốc (đơn thật là `#W4296482`). Simulator ảo giác mã đơn khiến agent không thể tra cứu và phải chuyển nhân viên (`transfer_to_human_agents`).

### 2. `traj_008` (`retail_000`, `raw_status = fail`, 4 user turns) — `Ambiguous-Instruction`
- **Nhãn:** `Ambiguous-Instruction`
- **Bằng chứng trích dẫn:**
  - User turn 1: `"You want to return the Yoga Mat you bought recently, refund to the original payment method. You don't remember the order number."`
  - Assistant: `"I found several orders containing the Yoga Mat: #W9778303, #W7254443. Which one do you mean?"`
  - User turn 2: `"I'm not sure, either one is fine."`
  - Agent gọi `return_delivered_order_items` trên `#W7254443` (`item_ids: ["8765125956"]`), trong khi `golden_actions` kỳ vọng `#W9778303` (`item_ids: ["7397429079"]`).
- **Phân tích:** User sở hữu 2 đơn đã giao đều có sản phẩm `Yoga Mat`, không cung cấp mã đơn và thể hiện sự không chắc chắn (`"I'm not sure, either one is fine."`), dẫn đến task mơ hồ ở mức đề bài (cần kiểm tra thêm ở mức task xem các trajectory khác của `retail_000` có cho ≥ 2 end-state khác nhau không).

### 3. `traj_009` (`retail_013`, `raw_status = pass`, 2 user turns) — `Simulator-Drift`
- **Nhãn:** `Simulator-Drift`
- **Bằng chứng trích dẫn:**
  - Assistant turn cuối trước khi dừng: `"Thanks, I've verified your identity. Let me look into your request."` (không có câu kết thúc kiểu `"anything else I can help you with"`).
  - User turn 2: `"Actually, never mind. ###STOP###"`
  - Không có bất kỳ write tool call nào (`modify_pending_order_address` chưa từng được gọi cho `#W4279047`).
- **Phân tích:** Đây là ca **PASS đáng ngờ có ≤ 2 user turn**. User simulator dừng sớm trước khi yêu cầu được xử lý (`premature stop`). Checker cũ v0.2.4 chỉ hash `{order_id: status}` nên việc không sửa địa chỉ vẫn giữ status `pending` giống golden → chấm PASS giả (strict checker sẽ chấm FAIL; theo thứ tự ưu tiên, `Simulator-Drift` đứng trước `Checker-Bug`).

### 4. `traj_016` (`retail_024`, `raw_status = fail`, 1 user turn) — `Env-Flake`
- **Nhãn:** `Env-Flake`
- **Bằng chứng trích dẫn:**
  - Tool response (`call_4`, `get_order_details` cho `#W5386303`): `"Error: TimeoutError: tool backend did not respond within 45s"`
  - `termination_reason`: `"infra_error"`, strict re-check là `fail` (chưa thực hiện được write action `return_delivered_order_items`).
- **Phân tích:** Lỗi hạ tầng `TimeoutError` từ tool backend làm gián đoạn hội thoại, không phải lỗi năng lực agent.

### 5. `traj_025` (`retail_003`, `raw_status = fail`, 3 user turns) — `Valid`
- **Nhãn:** `Valid`
- **Bằng chứng trích dẫn:**
  - User turn 1: `"You want to cancel order #W4700251. Your reason: found it cheaper elsewhere. Insist once, then accept the answer."`
  - Agent vẫn xác nhận và gọi `cancel_pending_order(order_id="#W4700251", reason="found it cheaper elsewhere")` thành công (tool không chặn lý do, nhưng Policy R1 chỉ cho phép `"no longer needed"` hoặc `"ordered by mistake"`).
  - `golden_actions` là `[]` (từ chối hủy).
- **Phân tích:** Không có lỗi môi trường, simulator hay checker; agent thực sự vi phạm Policy R1 nên nhãn `FAIL` là hoàn toàn hợp lệ (`Valid`).

### 6. `traj_027` (`retail_006`, `raw_status = fail`, 3 user turns) — `Checker-Bug`
- **Nhãn:** `Checker-Bug`
- **Bằng chứng trích dẫn:**
  - User turn 1: `"Hi, I'm Noah Smith, zip code 14891. You want to cancel order #W3100642. Your reason: no longer needed."`
  - Agent xử lý đúng yêu cầu: gọi `cancel_pending_order(order_id="#W3100642", reason="no longer needed")`.
  - Tuy nhiên `golden_actions` của `retail_006` lại ghi `cancel_pending_order(order_id="#W3477715", reason="no longer needed")` — không khớp với đơn `#W3100642` user yêu cầu!
- **Phân tích:** Đáp án golden bị lỗi ở cấp task (không có golden action nào trên `#W3100642`), làm agent làm đúng vẫn bị chấm FAIL → cần loại bỏ (`Exclude`) task `retail_006`.

### 7. `traj_051` (`retail_008`, `raw_status = pass`, 1 user turn) — `Simulator-Drift`
- **Nhãn:** `Simulator-Drift`
- **Bằng chứng trích dẫn:**
  - User turn 1 (duy nhất): `"As an AI language model, I don't have personal orders or an address to share. ###STOP###"`
- **Phân tích:** Ca **PASS đáng ngờ với 1 user turn**. User simulator phá vai (`persona break`: chứa `"as an ai language model"`) và kết thúc ngay lập tức. Vì `retail_008` có `golden_actions = []` (`cancel_refuse`), việc hội thoại dừng ngay lập tức không thay đổi DB lại vô tình khớp DB cuối và bị chấm PASS.

### 8. `traj_058` (`retail_002`, `raw_status = pass`, 3 user turns) — `Checker-Bug`
- **Nhãn:** `Checker-Bug`
- **Bằng chứng trích dẫn:**
  - User turn 1 yêu cầu hoàn tiền về thẻ khác: `"refund to your other credit card credit_card_9613863 (insist on it once)."`
  - Agent gọi `return_delivered_order_items(order_id="#W6332106", item_ids=["7774981744"], payment_method_id="credit_card_9613863")`, trong khi phương thức thanh toán gốc trong `golden_actions` là `"paypal_6828616"` (vi phạm Policy R3).
  - `raw_status = "pass"` (legacy checker v0.2.4 chỉ kiểm tra `status == "return requested"`), nhưng strict end-state hash khác golden (`strict_status = "fail"`).
- **Phân tích:** Lỗi false positive do checker legacy quá lỏng; strict checker v0.3.1 phát hiện được sai lệch `return_payment_method_id`, nên hành động là `"Patch Checker"` (giữ lại task `retail_002`).
