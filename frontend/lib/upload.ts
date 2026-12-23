import { API, api, ApiError } from "./api";

type DirectUpload = {
  key: string;
  url: string;
  fields: Record<string, string>;
};

export async function uploadMedia(path: string, file: Blob, filename: string, title?: string) {
  const form = new FormData();
  if (process.env.NEXT_PUBLIC_DIRECT_MEDIA_UPLOAD === "1") {
    const target = await api<DirectUpload>(`${path}/prepare`, {
      method: "POST",
      body: JSON.stringify({ filename, size: file.size }),
    });
    Object.entries(target.fields).forEach(([field, value]) => form.append(field, value));
    form.append("file", file, filename);
    const response = await fetch(target.url, { method: "POST", body: form });
    if (!response.ok) throw new ApiError(response.status, "Không tải được tệp lên kho lưu trữ");
    await api(`${path}/complete`, {
      method: "POST",
      body: JSON.stringify({ key: target.key, title }),
    });
    return;
  }

  form.append("file", file, filename);
  if (title) form.append("title", title);
  const response = await fetch(`${API}${path}`, {
    method: "POST",
    body: form,
    credentials: "include",
    headers: { "X-Requested-With": "fetch" },
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(response.status, data.detail ?? `Lỗi ${response.status}`);
  }
}
