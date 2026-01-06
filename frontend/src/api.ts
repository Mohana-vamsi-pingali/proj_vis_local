
import axios from 'axios';

const API_BASE = 'http://localhost:8001/api';

export interface Job {
    job_id: string;
    document_id: string;
    status: 'pending' | 'processing' | 'completed' | 'failed';
    error_message?: string;
    source_uri?: string;
    created_at?: string;
    updated_at?: string;
}

export interface Citation {
    citation_marker: string;
    document_id: string;
    text_snippet: string;
    page_number?: number;
    score: number;
}

export interface QueryResponse {
    answer: string;
    citations: Citation[];
}

// Upload File
export const uploadFile = async (file: File): Promise<{ job_id: string; document_id: string }> => {
    const formData = new FormData();
    formData.append('file', file);

    const response = await axios.post(`${API_BASE}/ingest/upload`, formData, {
        headers: {
            'Content-Type': 'multipart/form-data',
        },
    });
    return response.data;
};

// Get Job Status
export const getJobStatus = async (jobId: string): Promise<Job> => {
    const response = await axios.get(`${API_BASE}/jobs/${jobId}`);
    return response.data;
};

// Query
export const queryApi = async (query: string): Promise<QueryResponse> => {
    const response = await axios.post(`${API_BASE}/query/`, {
        query,
        filters: {} // Can extend later
    });
    return response.data;
};
