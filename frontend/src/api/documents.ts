import client from "./client";
import type { Document, DocumentListResponse } from "../types";

export const documentsApi = {
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return client
      .post<Document>("/documents/upload", form, {
        headers: { "Content-Type": "multipart/form-data" },
      })
      .then((r) => r.data);
  },

  list: (page = 1, pageSize = 10, fileType?: string) =>
    client
      .get<DocumentListResponse>("/documents/", {
        params: { page, page_size: pageSize, ...(fileType && { file_type: fileType }) },
      })
      .then((r) => r.data),

  get: (id: number) =>
    client.get<Document>(`/documents/${id}`).then((r) => r.data),

  delete: (id: number) => client.delete(`/documents/${id}`),
};
