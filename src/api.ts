// H5 uses the local Vite proxy; mini-program builds require an HTTPS API origin.
export let base = import.meta.env.VITE_API_BASE || "/api";
// #ifdef MP-WEIXIN
base = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000/api";
// #endif
export function api<T>(
  path: string,
  method: "GET" | "POST" | "PUT" | "DELETE" = "GET",
  data?: unknown,
): Promise<T> {
  return new Promise((resolve, reject) =>
    uni.request({
      url: base + path,
      method,
      data: data as any,
      timeout: 15000,
      header: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${uni.getStorageSync("token") || ""}`,
      },
      success: (r) => {
        if (r.statusCode >= 200 && r.statusCode < 300) resolve(r.data as T);
        else {
          if (r.statusCode === 401) uni.removeStorageSync("token");
          const d = (r.data as any)?.detail;
          reject(new Error(typeof d === "string" ? d : "请检查填写内容后重试"));
        }
      },
      fail: () => reject(new Error("连接失败，请确认服务已启动后重试")),
    }),
  );
}

export function uploadDishImage(
  filePath: string,
  kind = "dish-image",
): Promise<{ url: string }> {
  return new Promise((resolve, reject) =>
    uni.uploadFile({
      url: base + "/uploads/" + kind,
      filePath,
      name: "image",
      header: {
        Authorization: `Bearer ${uni.getStorageSync("token") || ""}`,
      },
      success: (response) => {
        try {
          const data = JSON.parse(response.data);
          if (data.url?.startsWith("/") && base.startsWith("http")) {
            data.url = base.replace(/\/api\/?$/, "") + data.url;
          }
          if (response.statusCode >= 200 && response.statusCode < 300)
            resolve(data);
          else reject(new Error(data.detail || "图片上传失败"));
        } catch {
          reject(new Error("图片上传失败"));
        }
      },
      fail: () => reject(new Error("图片上传失败，请检查网络后重试")),
    }),
  );
}
