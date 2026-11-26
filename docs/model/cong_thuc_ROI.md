# Định nghĩa ROI của kênh quảng cáo

ROI được tính qua năm công thức sau, áp dụng cho từng kênh $c$ và từng mẫu posterior.

---

## Công thức 1: Trọng số trễ của adstock

$$
w_i = \frac{\lambda^{\,i}}{\displaystyle\sum_{j=0}^{L-1} \lambda^{\,j}}, \qquad i = 0, 1, \dots, L-1
$$

Công thức này dùng để chia tác động của chi tiêu cho các ngày trễ $i$. Tác động giảm dần theo độ trễ và tổng các trọng số bằng 1.

- $L$: độ dài adstock, số ngày tối đa chi tiêu còn ảnh hưởng. Đặt $L = 28$, là lựa chọn thực tế và chưa có nguồn lý thuyết.
- $\lambda$: tốc độ giảm dần của tác động, có $\lambda \in (0, 1)$, prior $\text{Beta}(2, 2)$.

---

## Công thức 2: Adstock

$$
a_{c,t} = \sum_{i=0}^{L-1} w_i \, \tilde{x}_{c,\,t-i}, \qquad \tilde{x}_{c,t} = \frac{x_{c,t}}{x^{\text{scale}}_{c}}
$$

Công thức này tính mức tác động tích lũy của chi tiêu lên ngày $t$, là trung bình có trọng số của chi tiêu trong $L$ ngày gần nhất.

- $x_{c,t}$: chi tiêu gốc của kênh $c$ ngày $t$, theo tiền tệ của công ty.
- $x^{\text{scale}}_{c}$: chi tiêu lớn nhất của kênh $c$ trong kỳ train, dùng để chuẩn hóa.
- $\tilde{x}_{c,t}$: chi tiêu đã chuẩn hóa.

---

## Công thức 3: Bảo hòa Hill

$$
h_{c,t} = \frac{a_{c,t}^{\,s_c}}{a_{c,t}^{\,s_c} + K_c^{\,s_c}}
$$

Công thức này mô tả hiệu ứng bảo hòa: tác động tăng nhanh lúc đầu rồi chậm dần khi chi tiêu lớn.

- $K_c$: ngưỡng bảo hòa, là mức adstock mà tại đó đóng góp đạt một nửa mức tối đa. Prior $\text{Beta}(2, 2)$.
- $s_c$: độ dốc của đường cong. $s_c$ lớn thì đường cong dốc hơn. Prior $\text{Gamma}(3, 2)$, tự do.
- $h_{c,t}$: đóng góp sau bảo hòa, nằm trong khoảng $(0, 1)$.

---

## Công thức 4: Đóng góp doanh thu của kênh

$$
D_{c,t} = \beta_c \cdot h_{c,t} \cdot y^{\text{scale}}
$$

Công thức này chuyển đóng góp của kênh về đơn vị doanh thu.

- $\beta_c$: hệ số hiệu quả của kênh, không âm, prior $\text{HalfNormal}(0, 5)$.
- $y^{\text{scale}}$: thang đo của biến doanh thu, dùng để đưa kết quả về đơn vị doanh thu thật.

---

## Công thức 5: ROI của kênh

$$
\text{ROI}_c = \frac{\displaystyle\sum_{t \in \text{train}} D_{c,t}}{\displaystyle\sum_{t \in \text{train}} x_{c,t}}
$$

Công thức này tính doanh thu gia tăng do kênh tạo ra trên mỗi đơn vị chi tiêu, trong kỳ train.

- Tử số: tổng đóng góp doanh thu của kênh trên kỳ train.
- Mẫu số: tổng chi tiêu gốc của kênh trên kỳ train.

---

## Diễn giải và báo cáo

1. **Phạm vi.** ROI là ROI trung bình trên kỳ train, không phải ROI biên. Đây là doanh thu gia tăng do kênh tạo ra, tương đương ROAS gia tăng. Prior ROI chỉ dùng cho dự án có cùng định nghĩa doanh thu.
2. **Cách lấy prior ROI.** Prior ROI được lấy ngầm bằng prior predictive. Giữ toàn bộ mẫu thay vì chỉ lấy tóm tắt, vì log ROI có đuôi trái dài.
3. **Khi β gần 0.** Hệ số kênh bị đẩy về 0 không phải hiệu ứng dương được ước lượng chính xác. ROI của kênh đó được báo cáo là "không đủ bằng chứng".
4. **Cách báo cáo bất định.** Báo cáo trung bình, HDI 94% và xác suất trực tiếp, ví dụ P(ROI > 1).
5. **Kênh chi rất nhỏ.** Khi tỷ trọng chi dưới 1%, ROI có thể cực đoan. Ví dụ, một cặp display có ROI 215 khi chỉ chiếm 0,74% chi tiêu. Vì vậy các cặp này bị loại khỏi giai đoạn 2.
