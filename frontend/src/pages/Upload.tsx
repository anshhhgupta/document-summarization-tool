import { useCallback, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useDropzone } from "react-dropzone";
import { documentsApi } from "../api/documents";
import { summariesApi } from "../api/summaries";
import type { Document, SummaryType } from "../types";

const SUMMARY_TYPES: { value: SummaryType; label: string; desc: string }[] = [
  { value: "short", label: "Short", desc: "1–2 sentences, key point only" },
  { value: "medium", label: "Medium", desc: "One paragraph overview" },
  { value: "detailed", label: "Detailed", desc: "2–3 paragraphs in depth" },
];

type Step = "upload" | "configure" | "processing";

export default function Upload() {
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>("upload");
  const [uploadedDoc, setUploadedDoc] = useState<Document | null>(null);
  const [summaryType, setSummaryType] = useState<SummaryType>("medium");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");

  const onDrop = useCallback(
    async (accepted: File[]) => {
      if (!accepted[0]) return;
      setError("");
      setUploading(true);
      try {
        const doc = await documentsApi.upload(accepted[0]);
        setUploadedDoc(doc);
        setStep("configure");
      } catch (err: unknown) {
        const detail =
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
        setError(typeof detail === "string" ? detail : "Upload failed. Please try again.");
      } finally {
        setUploading(false);
      }
    },
    []
  );

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      "application/pdf": [".pdf"],
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
      "text/plain": [".txt"],
    },
    maxFiles: 1,
    disabled: uploading,
  });

  const handleGenerate = async () => {
    if (!uploadedDoc) return;
    setError("");
    setStep("processing");
    try {
      const summary = await summariesApi.generate(uploadedDoc.id, summaryType);
      navigate(`/summary/${summary.id}`);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Summarisation failed.");
      setStep("configure");
    }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-gray-900">Upload document</h2>
        <p className="text-sm text-gray-500 mt-0.5">PDF, DOCX, or TXT — up to 20 MB</p>
      </div>

      {error && (
        <div className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-4 py-3">
          {error}
        </div>
      )}

      {/* Step 1 — Drop zone */}
      {step === "upload" && (
        <div
          {...getRootProps()}
          className={`border-2 border-dashed rounded-xl p-12 text-center cursor-pointer transition-colors ${
            isDragActive
              ? "border-brand-500 bg-brand-50"
              : "border-gray-300 hover:border-brand-400 hover:bg-gray-50"
          } ${uploading ? "opacity-50 cursor-not-allowed" : ""}`}
        >
          <input {...getInputProps()} />
          <div className="text-4xl mb-3">📄</div>
          {uploading ? (
            <p className="text-gray-500 text-sm">Uploading…</p>
          ) : isDragActive ? (
            <p className="text-brand-600 font-medium">Drop it here</p>
          ) : (
            <>
              <p className="text-gray-700 font-medium">Drag & drop a file here</p>
              <p className="text-gray-400 text-sm mt-1">or click to browse</p>
              <p className="text-gray-400 text-xs mt-3">PDF · DOCX · TXT</p>
            </>
          )}
        </div>
      )}

      {/* Step 2 — Configure */}
      {step === "configure" && uploadedDoc && (
        <div className="space-y-5">
          <div className="bg-green-50 border border-green-200 rounded-xl p-4 flex items-start gap-3">
            <span className="text-green-500 text-lg">✓</span>
            <div>
              <p className="font-medium text-green-800 text-sm">{uploadedDoc.original_name}</p>
              <p className="text-green-600 text-xs mt-0.5">
                {uploadedDoc.file_type.toUpperCase()} ·{" "}
                {uploadedDoc.word_count?.toLocaleString() ?? "—"} words · ready
              </p>
            </div>
          </div>

          <div>
            <p className="text-sm font-medium text-gray-700 mb-3">Choose summary length</p>
            <div className="grid grid-cols-3 gap-3">
              {SUMMARY_TYPES.map((t) => (
                <button
                  key={t.value}
                  onClick={() => setSummaryType(t.value)}
                  className={`rounded-xl border-2 p-4 text-left transition-all ${
                    summaryType === t.value
                      ? "border-brand-500 bg-brand-50"
                      : "border-gray-200 hover:border-gray-300"
                  }`}
                >
                  <p className="font-medium text-sm text-gray-900">{t.label}</p>
                  <p className="text-xs text-gray-500 mt-0.5">{t.desc}</p>
                </button>
              ))}
            </div>
          </div>

          <div className="flex gap-3">
            <button
              onClick={handleGenerate}
              className="bg-brand-600 hover:bg-brand-700 text-white font-medium px-5 py-2 rounded-lg text-sm transition-colors"
            >
              Generate summary
            </button>
            <button
              onClick={() => { setUploadedDoc(null); setStep("upload"); }}
              className="border border-gray-300 text-gray-600 px-5 py-2 rounded-lg text-sm hover:bg-gray-50 transition-colors"
            >
              Upload different file
            </button>
          </div>
        </div>
      )}

      {/* Step 3 — Processing spinner */}
      {step === "processing" && (
        <div className="text-center py-16 space-y-3">
          <div className="inline-block w-10 h-10 border-4 border-brand-200 border-t-brand-600 rounded-full animate-spin" />
          <p className="text-gray-600 font-medium">Generating summary…</p>
          <p className="text-gray-400 text-sm">This may take 10–30 seconds</p>
        </div>
      )}
    </div>
  );
}
