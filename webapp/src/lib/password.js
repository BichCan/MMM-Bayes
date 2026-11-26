export const PASSWORD_MIN = 12;
export const PASSWORD_MAX = 128;

export function passwordRules(pw) {
  return [
    {
      ok: pw.length >= PASSWORD_MIN && pw.length <= PASSWORD_MAX,
      label: `Từ ${PASSWORD_MIN} đến ${PASSWORD_MAX} ký tự`,
      extra: pw.length < PASSWORD_MIN || pw.length > PASSWORD_MAX ? `đang có ${pw.length}` : null,
    },
    { ok: /[a-zà-ỹ]/.test(pw) && /[A-ZÀ-Ỹ]/.test(pw), label: "Có chữ hoa và chữ thường" },
    { ok: /\d/.test(pw), label: "Có ít nhất 1 chữ số" },
  ];
}

export const passwordValid = (pw) => passwordRules(pw).every((r) => r.ok);
