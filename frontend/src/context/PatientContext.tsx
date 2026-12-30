"use client";

import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { api, Patient } from "@/lib/api";

interface PatientContextValue {
  patients: Patient[];
  activePatient: Patient | null;
  setActivePatientId: (id: string) => void;
  refreshPatients: () => Promise<void>;
  uiLang: "en" | "bn";
  setUiLang: (lang: "en" | "bn") => void;
  loading: boolean;
  serviceError: string | null;
}

const PatientContext = createContext<PatientContextValue | null>(null);

export function PatientProvider({ children }: { children: React.ReactNode }) {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [uiLang, setUiLang] = useState<"en" | "bn">("en");
  const [loading, setLoading] = useState(true);
  const [serviceError, setServiceError] = useState<string | null>(null);

  const refreshPatients = useCallback(async () => {
    try {
      const list = await api.listPatients();
      setPatients(list);
      setServiceError(null);
      setActiveId((prev) => {
        if (prev && list.some((p) => p.id === prev)) return prev;
        return list.length > 0 ? list[0].id : null;
      });
    } catch {
      setServiceError("Unable to reach MedTrust health service right now. Please check your connection and try again.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshPatients();
  }, [refreshPatients]);

  const activePatient = patients.find((p) => p.id === activeId) || patients[0] || null;

  return (
    <PatientContext.Provider
      value={{
        patients,
        activePatient,
        setActivePatientId: setActiveId,
        refreshPatients,
        uiLang,
        setUiLang,
        loading,
        serviceError,
      }}
    >
      {children}
    </PatientContext.Provider>
  );
}

export function usePatient() {
  const ctx = useContext(PatientContext);
  if (!ctx) throw new Error("usePatient must be used within PatientProvider");
  return ctx;
}
