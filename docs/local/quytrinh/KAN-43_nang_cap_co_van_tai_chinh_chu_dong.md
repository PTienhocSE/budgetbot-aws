# Báo Cáo Quy Trình Thực Hiện Task KAN-43

> **Ticket:** KAN-43  
> **Tiêu đề:** `[Web] Nâng cấp Cố vấn Tài chính Chủ động: Dự báo Ngân sách, Rò rỉ Chi tiêu & Mô phỏng Mục tiêu`  
> **Người thực hiện:** Võ Hồng Đức  
> **Trạng thái:** Hoàn thành (Done)  
> **Thời gian cập nhật:** 27/11/2026  

---

## 1. Mục Tiêu & Yêu Cầu Nghiệp Vụ

Task **KAN-43** nâng cấp toàn diện tab **Cố vấn tài chính** (`/coach`) trên cả Backend (FastAPI) và Frontend (React), chuyển đổi từ màn hình nhận xét tĩnh sang **trung tâm tư vấn tài chính chủ động & hỗ trợ ra quyết định** với 3 trụ cột chính:

1. **Dự báo Cuối tháng & Phát hiện Rò rỉ Chi tiêu (Run-rate Forecast & Leaks/Anomalies):**
   - Tự động tính toán tốc độ chi trung bình/ngày (`daily_burn_rate`), dự kiến tổng chi cuối tháng (`projected_expense`), dự kiến số dư cuối tháng (`projected_net`) và so sánh biến động so với tháng trước ngay khi mở tab (không tốn chi phí token LLM).
   - Theo dõi rủi ro từng hạn mức đang đặt (`/caps`) theo 4 trạng thái: `safe` (An toàn), `warning` (Cảnh báo ≥80%), `at_risk` (Nguy cơ vượt cuối tháng dù hiện tại chưa vượt), `exceeded` (Đã vượt) kèm **mức chi tối đa an toàn mỗi ngày** cho những ngày còn lại.
   - Gợi ý đặt nhanh hạn mức 1-click cho các danh mục chi cao chưa có cap.
   - Phát hiện **Chi tiêu lặp lại (Recurring Leaks)** (gom nhóm giao dịch lặp lại trong tháng + quy đổi tác động cả năm) và **Khoản chi đột biến (Anomalies)** (vượt ≥ 2x trung bình danh mục trong 3 tháng).

2. **Công cụ Lập kế hoạch Mục tiêu Tiết kiệm & Thử kịch bản "Có nên mua?" (Goal Planner & What-If Simulator):**
   - **Mục tiêu tiết kiệm (Savings Goal Planner):** Người dùng nhập mục tiêu (tên, số tiền, số tháng), hệ thống đối chiếu với thặng dư trung bình 3 tháng để đánh giá mức độ khả thi (`feasible`, `achievable_with_cuts`, `stretch`, `no_data`), gợi ý mức cắt giảm theo từng danh mục không thiết yếu kèm nút **Áp dụng** trực tiếp vào `/caps`, và cho phép lưu/xem/xóa danh sách mục tiêu trong PostgreSQL/SQLite.
   - **Mô phỏng mua sắm (What-If Purchase Simulator):** Kiểm tra tác động của một khoản dự chi (trả 1 lần hoặc trả góp 3/6/12 tháng) lên số dư dự kiến cuối tháng, kiểm tra vượt hạn mức danh mục và ảnh hưởng đến các mục tiêu tiết kiệm đang hoạt động, từ đó đưa ra khuyến nghị (`safe` / `caution` / `delay`) kèm gợi ý số tháng chia nhỏ phù hợp.

3. **Nâng cấp Báo cáo Cố vấn AI Chuyên sâu (`GET /coach`):**
   - Bổ sung ngữ cảnh thực tế vào prompt cho AI: Tổng thu nhập tháng, Hạn mức `/caps`, Dự báo cuối tháng, Rò rỉ chi tiêu và Mục tiêu tiết kiệm.
   - Cải thiện `LocalAI.chat` fallback để sinh khuyến nghị dựa trên số liệu thực tế của user thay vì văn bản cứng.
   - Lưu cache báo cáo AI gần nhất theo `user_id` trong `localStorage` kèm timestamp cập nhật.

---

## 2. Sơ Đồ Kiến Trúc & Luồng Dữ Liệu

```mermaid
flowchart TD
    subgraph CoachUI["Giao diện Cố vấn Tài chính (Coach.jsx)"]
        ForecastSec["Khu vực 1: Dự báo & Rò rỉ\n(KPIs, Cap Forecast, Leaks, Anomalies)"]
        PlannerSec["Khu vực 2: Lập kế hoạch & Mô phỏng\n(Savings Goal Planner & What-If Simulator)"]
        AIReportSec["Khu vực 3: Báo cáo AI Chuyên sâu\n(Donut Chart, Action Plan, Suggested Caps)"]
    end

    subgraph BackendAPI["Backend FastAPI (src/app.py & src/handlers.py)"]
        GetForecast["GET /coach/forecast"]
        PostGoalPlan["POST /coach/goal-plan"]
        GoalsCRUD["GET/POST/DELETE /coach/goals"]
        PostSim["POST /coach/simulate-purchase"]
        GetCoach["GET /coach"]
        PostCaps["POST /caps"]
    end

    subgraph CoreLogic["Domain Logic & Persistence"]
        AdvisorPy["src/advisor.py\n(build_forecast, plan_savings_goal, simulate_purchase)"]
        GoalsStore["src/adapters/goals.py\n(PostgreSQL / SQLite: savings_goals)"]
        CapsStore["src/adapters/caps.py\n(budget_caps)"]
        UserStore["src/adapters/userstore.py\n(transactions)"]
        AIAdapter["src/adapters/ai.py\n(BedrockAI / LocalAI)"]
    end

    ForecastSec -->|Load tự động| GetForecast
    PlannerSec -->|Tính kế hoạch| PostGoalPlan
    PlannerSec -->|Lưu/Xóa mục tiêu| GoalsCRUD
    PlannerSec -->|Mô phỏng mua sắm| PostSim
    PlannerSec -->|Áp dụng cap đề xuất| PostCaps
    AIReportSec -->|Tạo báo cáo AI| GetCoach
    AIReportSec -->|Áp dụng cap| PostCaps

    GetForecast --> AdvisorPy
    PostGoalPlan --> AdvisorPy
    PostSim --> AdvisorPy
    GoalsCRUD --> GoalsStore
    AdvisorPy --> UserStore
    AdvisorPy --> CapsStore
    GetCoach --> AdvisorPy
    GetCoach --> AIAdapter
```

---

## 3. Chi Tiết Triển Khai Kỹ Thuật

### 3.1. Backend (`src/`)
- **[`src/advisor.py`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/src/advisor.py):**
  - `build_forecast()`: Tính `daily_burn_rate`, `projected_expense`, `projected_net`, `cap_forecasts` (với `safe_daily_allowance`), `uncapped_top_categories`, `recurring_leaks`, `anomalies` và `baseline` 3 tháng gần nhất. Xử lý tách biệt tháng hiện tại, tháng quá khứ (`days_remaining = 0`, giữ nguyên chi thực tế) và tháng tương lai.
  - `plan_savings_goal()`: Tính `monthly_required`, `current_surplus`, `monthly_gap`, đánh giá `feasibility`, và phân bổ mức cắt giảm theo trọng số các nhóm chi không thiết yếu (`Shopping`, `Entertainment`, `Subscriptions`, `Food`, `Other`, `Transport`) thành `recommended_cuts`.
  - `simulate_purchase()`: Đánh giá khoản dự chi theo hình thức trả 1 lần hoặc trả góp (`monthly_hit`), đối chiếu `projected_net`, hạn mức danh mục và tổng nhu cầu mục tiêu tiết kiệm (`goals`).
- **[`src/adapters/goals.py`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/src/adapters/goals.py):**
  - Tạo bảng `savings_goals` tương thích cả **PostgreSQL** (production) và **SQLite** (local/test), sử dụng định dạng `goal_<hex>` an toàn trên URL cho route `DELETE /coach/goals/{goal_id}`.
- **[`src/handlers.py`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/src/handlers.py) & [`src/app.py`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/src/app.py):**
  - Bổ sung các endpoint được bảo vệ bởi JWT: `GET /coach/forecast`, `POST /coach/goal-plan`, `POST /coach/simulate-purchase`, `GET /coach/goals`, `POST /coach/goals`, `DELETE /coach/goals/{goal_id}`.
  - Nâng cấp `handle_coach()` để nạp thêm thu nhập, hạn mức đang bật, dự báo cuối tháng, rò rỉ chi tiêu và mục tiêu tiết kiệm vào prompt AI.
- **[`src/adapters/ai.py`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/src/adapters/ai.py):**
  - Cập nhật nhánh `/coach` trong `LocalAI.chat` để phân tích từ dữ liệu thật thông qua `advisor.build_forecast()`.

### 3.2. Frontend (`frontend-react/src/`)
- **[`frontend-react/src/pages/Coach.jsx`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/frontend-react/src/pages/Coach.jsx) & [`Coach.css`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/frontend-react/src/pages/Coach.css):**
  - Thiết kế 3 khu vực Glassmorphism đồng bộ với `Limits.css`.
  - Thanh tiến độ 2 lớp (đã chi thực tế + dự kiến cuối tháng) cho bảng dự báo hạn mức.
  - Form Goal Planner và Purchase Simulator hỗ trợ live preview tiền tệ VNĐ, quick presets và `GlassSelect`.
  - Nút áp dụng hạn mức kết nối trực tiếp `POST /caps` và tự động đồng bộ lại bảng Dự báo Hạn mức.
  - Lưu cache báo cáo AI gần nhất theo `user_id` trong `localStorage`.
- **[`frontend-react/src/context/LanguageContext.jsx`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/frontend-react/src/context/LanguageContext.jsx):**
  - Bổ sung đầy đủ bộ từ khóa song ngữ Anh/Việt (`coach.*`) cho toàn bộ phần dự báo, rò rỉ, đột biến, mục tiêu tiết kiệm và mô phỏng chi tiêu.

---

## 4. Kết Quả Kiểm Thử & Xác Minh

### 4.1. Backend Tests (Pytest)
Bổ sung suite kiểm thử [`tests/test_coach_advisor.py`](file:///e:/Work/Developer/University's%20Studies/DATN/budgetbot-aws/tests/test_coach_advisor.py) gồm 4 test cases (dự báo run-rate + rò rỉ + đột biến + rủi ro hạn mức, CRUD mục tiêu tiết kiệm + tính kế hoạch cắt giảm, mô phỏng mua sắm + `/coach`, và kiểm thử đơn vị tháng quá khứ).

```powershell
.\.venv\Scripts\python.exe -m pytest tests
======================= 74 passed, 3 warnings in 20.89s =======================
```
- Kết quả: **74/74 tests passed (100%)**.

### 4.2. Frontend Production Build (Vite)
```powershell
npm run build
✓ 912 modules transformed.
dist/index.html                   1.02 kB │ gzip:   0.61 kB
dist/assets/index-BKejdXIc.css   44.67 kB │ gzip:   8.40 kB
dist/assets/index-DtMvwPlx.js   960.34 kB │ gzip: 282.63 kB
✓ built in 753ms
```
- Kết quả: **Vite production build thành công (0 errors)**.
