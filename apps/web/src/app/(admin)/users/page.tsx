"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, KeyRound, ShieldOff, UserPlus } from "lucide-react";
import { apiFetch, type UserRole } from "@/lib/api";

interface UserRecord {
  user_id: string;
  email: string;
  display_name: string;
  roles: UserRole[];
  active: boolean;
  preferences: {
    preferred_length_unit: "mm" | "cm";
    decimal_places: number;
    citation_format: "long" | "short";
  };
}

interface PairedDevice {
  workstation_id: string;
  user_id: string;
  workstation_label: string;
  paired_at: string;
  revoked: boolean;
}

export default function AdminUsersPage() {
  const [users, setUsers] = useState<UserRecord[]>([]);
  const [devices, setDevices] = useState<PairedDevice[]>([]);
  const [issuedCode, setIssuedCode] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newRole, setNewRole] = useState<UserRole>("radiologist");

  const load = useCallback(async () => {
    try {
      const [u, d] = await Promise.all([
        apiFetch<UserRecord[]>("/api/v1/users"),
        apiFetch<PairedDevice[]>("/api/v1/pairing/devices"),
      ]);
      setUsers(u);
      setDevices(d);
    } catch {
      // Offline safe
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim() || !newEmail.trim()) return;
    await apiFetch("/api/v1/users", {
      method: "POST",
      body: JSON.stringify({
        user_id: `usr_${Date.now()}`,
        email: newEmail.trim(),
        display_name: newName.trim(),
        roles: [newRole],
        active: true,
        preferences: {
          preferred_length_unit: "mm",
          decimal_places: 1,
          citation_format: "long",
          custom_macros: {},
        },
      }),
    });
    setNewName("");
    setNewEmail("");
    await load();
  };

  const handleIssuePairing = async (userId: string) => {
    const res = await apiFetch<{ code: string }>("/api/v1/pairing/tokens", {
      method: "POST",
      body: JSON.stringify({ user_id: userId, workstation_label: "Diagnostic Workstation", ttl_minutes: 5 }),
    });
    setIssuedCode(res.code);
  };

  const handleRevoke = async (workstationId: string) => {
    await apiFetch(`/api/v1/pairing/devices/${workstationId}/revoke`, { method: "POST" });
    await load();
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">Users, RBAC &amp; Workstation Pairing</h1>
          <p className="text-xs text-slate-400">
            Provision clinical roles, configure per-radiologist measurement rounding/citation formats, issue 5-minute pairing tokens, or download the optional Option 2 Windows Local OCR Agent.
          </p>
        </div>
        <a
          href="/api/v1/agent/installer/windows"
          download="RadDictation-OCR-Agent-Install.cmd"
          className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-600/20 px-3.5 text-xs font-semibold text-sky-200 transition hover:bg-sky-600/35"
        >
          <Download className="h-3.5 w-3.5" />
          Download Pre-Paired Windows OCR Agent
        </a>
      </div>

      {issuedCode && (
        <div className="rounded-lg border border-emerald-500/50 bg-emerald-500/10 p-4 text-xs text-emerald-200">
          <strong>Single-Use Workstation Pairing Code (5-min TTL):</strong>{" "}
          <span className="ml-2 rounded bg-slate-950 px-2.5 py-1 font-mono text-base font-bold text-white">
            {issuedCode}
          </span>
        </div>
      )}

      {/* Create User Form */}
      <form
        onSubmit={handleCreateUser}
        className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs"
      >
        <div className="flex-1 min-w-[180px]">
          <label className="block text-slate-400">Display Name</label>
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Dr. Sarah Patel"
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
          />
        </div>
        <div className="flex-1 min-w-[180px]">
          <label className="block text-slate-400">Email</label>
          <input
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            placeholder="spatel@hospital.org"
            className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
          />
        </div>
        <div>
          <label className="block text-slate-400">Role</label>
          <select
            value={newRole}
            onChange={(e) => setNewRole(e.target.value as UserRole)}
            className="mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
          >
            <option value="radiologist">Radiologist</option>
            <option value="demo_presenter">Demo Presenter</option>
            <option value="dataset_curator">Dataset Curator</option>
            <option value="super_admin">Super Admin</option>
          </select>
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-500"
        >
          <UserPlus className="h-3.5 w-3.5" />
          Provision User
        </button>
      </form>

      {/* Users Table */}
      <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/50">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 bg-slate-950 text-slate-400">
            <tr>
              <th className="px-4 py-2.5">User</th>
              <th className="px-4 py-2.5">Roles</th>
              <th className="px-4 py-2.5">Preferences</th>
              <th className="px-4 py-2.5 text-right">Workstation Pairing</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {users.map((u) => (
              <tr key={u.user_id}>
                <td className="px-4 py-3">
                  <div className="font-semibold text-white">{u.display_name}</div>
                  <div className="text-[11px] text-slate-400">{u.email}</div>
                </td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap gap-1">
                    {u.roles.map((r) => (
                      <span key={r} className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-sky-300">
                        {r}
                      </span>
                    ))}
                  </div>
                </td>
                <td className="px-4 py-3 font-mono text-[11px] text-slate-300">
                  {u.preferences.preferred_length_unit} ({u.preferences.decimal_places} dec) ·{" "}
                  {u.preferences.citation_format}
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => handleIssuePairing(u.user_id)}
                    className="inline-flex items-center gap-1 rounded border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-300 hover:bg-sky-500/20"
                  >
                    <KeyRound className="h-3 w-3" />
                    Issue 5m Pairing Code
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Paired Devices & Revocation */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
        <h2 className="text-sm font-bold text-white">Paired Desktop Workstations</h2>
        {devices.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">No desktop agents paired yet.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {devices.map((d) => (
              <div
                key={d.workstation_id}
                className="flex items-center justify-between rounded border border-slate-800 bg-slate-950 p-3 text-xs"
              >
                <div>
                  <span className="font-mono font-bold text-white">{d.workstation_id}</span> ·{" "}
                  <span className="text-slate-300">{d.workstation_label}</span> (User: {d.user_id})
                </div>
                {d.revoked ? (
                  <span className="rounded bg-rose-500/20 px-2 py-0.5 text-[11px] text-rose-300">Revoked</span>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleRevoke(d.workstation_id)}
                    className="inline-flex items-center gap-1 rounded bg-rose-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-rose-500"
                  >
                    <ShieldOff className="h-3 w-3" />
                    Revoke Device
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
