import { API, api, ApiError } from "./api";

type DirectUpload = {
  key: string;
  url: string;
  fields: Record<string, string>;
};

export async function uploadMedia(path: string, file: Blob, filename: string, title?: string) {
  const form = new FormData();
  if (process.env.NEXT_PUBLIC_DIRECT_MEDIA_UPLOAD === "1") {
    const key = await postToObjectStore(path, file, filename, form);
    await api(`${path}/complete`, {
      method: "POST",
      body: JSON.stringify({ key, title }),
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


export async function stageAssignmentAudio(path: string, file: File): Promise<string> {
  if (process.env.NEXT_PUBLIC_DIRECT_MEDIA_UPLOAD === "1") {
    return postToObjectStore(path, file, file.name, new FormData());
  }
  const form = new FormData();
  form.append("file", file);
  const result = await api<{ key: string }>(path, {
    method: "POST",
    body: form,
  });
  return result.key;
}

async function postToObjectStore(path: string, file: Blob, filename: string, form: FormData) {
  const target = await api<DirectUpload>(`${path}/prepare`, {
    method: "POST",
    body: JSON.stringify({ filename, size: file.size }),
  });
  Object.entries(target.fields).forEach(([field, value]) => form.append(field, value));
  form.append("file", file, filename);
  const response = await fetch(target.url, { method: "POST", body: form });
  if (!response.ok) throw new ApiError(response.status, "Không tải được tệp lên kho lưu trữ");
  return target.key;
}
