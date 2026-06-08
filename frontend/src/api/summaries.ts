import client from "./client";
import type {
  Summary,
  SummaryHistoryResponse,
  SummarySearchResponse,
  SummaryStatsResponse,
  SummaryType,
  SummaryWithDocument,
} from "../types";

export const summariesApi = {
  generate: (documentId: number, summaryType: SummaryType) =>
    client
      .post<Summary>("/summaries/generate", {
        document_id: documentId,
        summary_type: summaryType,
      })
      .then((r) => r.data),

  history: (page = 1, pageSize = 10, summaryType?: SummaryType) =>
    client
      .get<SummaryHistoryResponse>("/summaries/history", {
        params: {
          page,
          page_size: pageSize,
          ...(summaryType && { summary_type: summaryType }),
        },
      })
      .then((r) => r.data),

  search: (q: string, summaryType?: SummaryType) =>
    client
      .get<SummarySearchResponse>("/summaries/search", {
        params: { q, ...(summaryType && { summary_type: summaryType }) },
      })
      .then((r) => r.data),

  stats: () =>
    client.get<SummaryStatsResponse>("/summaries/stats").then((r) => r.data),

  getById: (id: number) =>
    client.get<SummaryWithDocument>(`/summaries/${id}`).then((r) => r.data),

  forDocument: (docId: number) =>
    client
      .get<Summary[]>(`/summaries/document/${docId}`)
      .then((r) => r.data),

  delete: (id: number) => client.delete(`/summaries/${id}`),
};
