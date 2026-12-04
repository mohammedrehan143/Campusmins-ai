const DEFAULT_API_URL = "https://campusmins-ai.onrender.com/api/v1";

function normalizeApiBaseUrl(rawUrl?: string): string {
  const trimmed = (rawUrl || "").trim().replace(/\/+$/, "");
  if (!trimmed) {
    return DEFAULT_API_URL;
  }
  const deduped = trimmed.replace(/(\/api\/v1)+$/i, "/api/v1");
  return /\/api\/v1$/i.test(deduped) ? deduped : `${deduped}/api/v1`;
}

export const API_BASE_URL = normalizeApiBaseUrl(process.env.NEXT_PUBLIC_API_URL);

async function parseErrorResponse(res: Response, fallback: string): Promise<string> {
  try {
    const data = await res.json();
    return data?.detail || data?.error || fallback;
  } catch {
    return `${fallback} (HTTP ${res.status})`;
  }
}

function getAuthHeader(): Record<string, string> {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("campusmind_token");
    if (token) {
      return { Authorization: `Bearer ${token}` };
    }
  }
  return {};
}

export const api = {
  async getHealth() {
    const res = await fetch(`${API_BASE_URL}/health`);
    return res.json();
  },

  async login(credentials: { email: string; password: string }) {
    const res = await fetch(`${API_BASE_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(credentials),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Login failed"));
    }
    const data = await res.json();
    if (typeof window !== "undefined") {
      localStorage.setItem("campusmind_token", data.access_token);
      localStorage.setItem("campusmind_user", JSON.stringify(data.user));
    }
    return data;
  },

  async quickDemoLogin(role: 'student' | 'faculty' | 'department_admin' | 'super_admin' = 'student') {
    const email = `${role}@campusmind.edu`;
    const password = `Demo${role.charAt(0).toUpperCase() + role.slice(1)}2026!`;
    const full_name = `${role.replace('_', ' ').replace(/\b\w/g, l => l.toUpperCase())} User`;

    try {
      return await this.login({ email, password });
    } catch (e) {
      return await this.register({
        email,
        password,
        full_name,
        role,
      });
    }
  },

  logout() {
    if (typeof window !== "undefined") {
      localStorage.removeItem("campusmind_token");
      localStorage.removeItem("campusmind_user");
      window.dispatchEvent(new Event("roleChanged"));
    }
  },

  async register(payload: { email: string; full_name: string; password: string; role?: string }) {
    const res = await fetch(`${API_BASE_URL}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Registration failed"));
    }
    const data = await res.json();
    if (typeof window !== "undefined") {
      localStorage.setItem("campusmind_token", data.access_token);
      localStorage.setItem("campusmind_user", JSON.stringify(data.user));
    }
    return data;
  },

  async getMe() {
    const res = await fetch(`${API_BASE_URL}/auth/users/me`, {
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) return null;
    return res.json();
  },

  async listDocuments(params?: { category?: string; academic_year?: string }) {
    let url = `${API_BASE_URL}/documents`;
    const query = new URLSearchParams();
    if (params?.category) query.append("document_category", params.category);
    if (params?.academic_year) query.append("academic_year", params.academic_year);
    if (query.toString()) url += `?${query.toString()}`;

    const res = await fetch(url, { headers: { ...getAuthHeader() } });
    if (!res.ok) return [];
    return res.json();
  },

  async getKnowledgeCategories() {
    const res = await fetch(`${API_BASE_URL}/documents/categories`, { headers: { ...getAuthHeader() } });
    if (!res.ok) return [];
    return res.json();
  },

  async ingestOfficialUrl(formData: FormData) {
    const res = await fetch(`${API_BASE_URL}/documents/ingest-url`, {
      method: "POST",
      headers: { ...getAuthHeader() },
      body: formData,
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to ingest official URL"));
    }
    return res.json();
  },

  async uploadDocument(formData: FormData) {
    const res = await fetch(`${API_BASE_URL}/documents/upload`, {
      method: "POST",
      headers: { ...getAuthHeader() },
      body: formData,
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to upload document"));
    }
    return res.json();
  },

  async bulkUploadDocuments(formData: FormData) {
    const res = await fetch(`${API_BASE_URL}/documents/bulk-upload`, {
      method: "POST",
      headers: { ...getAuthHeader() },
      body: formData,
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to bulk upload documents"));
    }
    return res.json();
  },

  async getBulkDocumentStatus(documentIds: string[]) {
    if (!documentIds.length) return [];
    const res = await fetch(`${API_BASE_URL}/documents/bulk/status`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ document_ids: documentIds }),
    });
    if (!res.ok) return [];
    return res.json();
  },

  async retryDocument(documentId: string) {
    const res = await fetch(`${API_BASE_URL}/documents/${documentId}/retry`, {
      method: "POST",
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to retry document ingestion"));
    }
    return res.json();
  },

  async bulkRetryDocuments(documentIds: string[]) {
    const res = await fetch(`${API_BASE_URL}/documents/bulk/retry`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ document_ids: documentIds }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to retry failed documents"));
    }
    return res.json();
  },

  async deleteDocument(documentId: string) {
    const res = await fetch(`${API_BASE_URL}/documents/${documentId}`, {
      method: "DELETE",
      headers: { ...getAuthHeader() },
    });
    return res.ok;
  },

  async sendChatMessage(payload: {
    message: string;
    conversation_id?: string;
    academic_year?: string;
    document_category?: string;
  }) {
    const res = await fetch(`${API_BASE_URL}/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to send message"));
    }
    return res.json();
  },

  async listConversations() {
    const res = await fetch(`${API_BASE_URL}/chat/conversations`, {
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) return [];
    return res.json();
  },

  async getConversationMessages(conversationId: string) {
    const res = await fetch(`${API_BASE_URL}/chat/conversations/${conversationId}/messages`, {
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) return [];
    return res.json();
  },

  async deleteConversation(conversationId: string) {
    const res = await fetch(`${API_BASE_URL}/chat/conversations/${conversationId}`, {
      method: "DELETE",
      headers: { ...getAuthHeader() },
    });
    return res.ok;
  },

  async submitFeedback(payload: { message_id: string; rating: number; comment?: string }) {
    const res = await fetch(`${API_BASE_URL}/feedback`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify(payload),
    });
    return res.json();
  },

  async comparePolicies(docAId: string, docBId: string, topicFocus?: string) {
    const res = await fetch(`${API_BASE_URL}/policies/compare`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ document_id_a: docAId, document_id_b: docBId, topic_focus: topicFocus || null }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Comparison failed"));
    }
    return res.json();
  },

  async listConflicts(status?: string) {
    let url = `${API_BASE_URL}/policies/conflicts`;
    if (status) url += `?review_status=${status}`;
    const res = await fetch(url, { headers: { ...getAuthHeader() } });
    if (!res.ok) return [];
    return res.json();
  },

  async updateConflictStatus(conflictId: string, reviewStatus: string) {
    const res = await fetch(`${API_BASE_URL}/policies/conflicts/${conflictId}?review_status=${reviewStatus}`, {
      method: "PATCH",
      headers: { ...getAuthHeader() },
    });
    return res.json();
  },

  async getAdminAnalytics() {
    const res = await fetch(`${API_BASE_URL}/admin/analytics`, {
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) return null;
    return res.json();
  },

  async getEvaluationRuns() {
    const res = await fetch(`${API_BASE_URL}/evaluation/runs`, {
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) return [];
    return res.json();
  },

  async triggerEvaluationRun(datasetName = "college_benchmark_100.json", sampleSize?: number, pipelineType = "hybrid_agentic") {
    const res = await fetch(`${API_BASE_URL}/evaluation/run`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ dataset_name: datasetName, sample_size: sampleSize, pipeline_type: pipelineType }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to run evaluation"));
    }
    return res.json();
  },

  async compareEvaluationPipelines(datasetName = "college_benchmark_100.json", sampleSize = 5) {
    const res = await fetch(`${API_BASE_URL}/evaluation/compare-pipelines`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ dataset_name: datasetName, sample_size: sampleSize }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to compare evaluation pipelines"));
    }
    return res.json();
  },

  async getKnowledgeGapStats() {
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps/stats`, {
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to load knowledge gap stats"));
    }
    return res.json();
  },

  async listKnowledgeGaps(params?: {
    status?: string;
    search?: string;
    topic?: string;
    department_id?: string;
    page?: number;
    page_size?: number;
  }) {
    const sp = new URLSearchParams();
    if (params?.status && params.status !== "all") sp.set("status", params.status);
    if (params?.search) sp.set("search", params.search);
    if (params?.topic && params.topic !== "all") sp.set("topic", params.topic);
    if (params?.department_id && params.department_id !== "all") sp.set("department_id", params.department_id);
    if (params?.page) sp.set("page", String(params.page));
    if (params?.page_size) sp.set("page_size", String(params.page_size));
    const qs = sp.toString();
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps${qs ? `?${qs}` : ""}`, {
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to load knowledge gaps"));
    }
    return res.json();
  },

  async getKnowledgeGapDetail(gapId: string) {
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps/${gapId}`, {
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to load knowledge gap details"));
    }
    return res.json();
  },

  async updateKnowledgeGapStatus(gapId: string, status: string, note?: string) {
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps/${gapId}/status`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ status, note }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to update status"));
    }
    return res.json();
  },

  async addKnowledgeGapNote(gapId: string, note: string) {
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps/${gapId}/notes`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ note }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to add note"));
    }
    return res.json();
  },

  async uploadKnowledgeGapDocument(gapId: string, formData: FormData) {
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps/${gapId}/upload-document`, {
      method: "POST",
      headers: { ...getAuthHeader() },
      body: formData,
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to upload document"));
    }
    return res.json();
  },

  async verifyKnowledgeGap(gapId: string) {
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps/${gapId}/verify`, {
      method: "POST",
      headers: { ...getAuthHeader() },
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Verification failed"));
    }
    return res.json();
  },

  async resolveKnowledgeGap(gapId: string, resolutionNotes?: string) {
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps/${gapId}/resolve`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ resolution_notes: resolutionNotes || null }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to resolve knowledge gap"));
    }
    return res.json();
  },

  async rejectKnowledgeGap(gapId: string, rejectionReason: string) {
    const res = await fetch(`${API_BASE_URL}/admin/knowledge-gaps/${gapId}/reject`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeader(),
      },
      body: JSON.stringify({ rejection_reason: rejectionReason }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorResponse(res, "Failed to reject knowledge gap"));
    }
    return res.json();
  },
};
