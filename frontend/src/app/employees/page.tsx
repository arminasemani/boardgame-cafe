'use client';

import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import { Employee, UserRole } from "@/types";
import { toPersianDigits, formatDurationPersian, toDatetimeLocalString, fromDatetimeLocalString } from "@/lib/utils";
import { showToast } from "@/components/Toast";
import { canAccessManagement, getStoredUser } from "@/lib/auth";
import LiveTimer from "@/components/LiveTimer";

export default function EmployeesPage() {
  const [employees, setEmployees] = useState<any[]>([]);
  const [summary, setSummary] = useState<any>(null);
  const [period, setPeriod] = useState<"daily" | "weekly" | "monthly">("daily");
  const [loading, setLoading] = useState(true);

  // Shifts state
  const [shifts, setShifts] = useState<any[]>([]);
  const [shiftsLoading, setShiftsLoading] = useState(false);
  const [shiftFilterEmpId, setShiftFilterEmpId] = useState<string>("all");

  // Add Employee Modal
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("staff");
  const [notes, setNotes] = useState("");

  // Edit Employee Modal (Requirement 3: ویرایش نام و مشخصات کاربران)
  const [editingEmp, setEditingEmp] = useState<any | null>(null);
  const [editName, setEditName] = useState("");
  const [editPhone, setEditPhone] = useState("");
  const [editUsername, setEditUsername] = useState("");
  const [editRole, setEditRole] = useState<UserRole>("staff");
  const [editNotes, setEditNotes] = useState("");
  const [editIsActive, setEditIsActive] = useState(true);
  const [savingEmp, setSavingEmp] = useState(false);

  // Password / Account Modal
  const [accountModalEmp, setAccountModalEmp] = useState<any | null>(null);
  const [accountUsername, setAccountUsername] = useState("");
  const [accountPassword, setAccountPassword] = useState("");
  const [savingAccount, setSavingAccount] = useState(false);

  // Edit Shift Modal (Requirement 4: ویرایش ساعت ورود و خروج شیفت)
  const [editingShift, setEditingShift] = useState<any | null>(null);
  const [shiftStartTime, setShiftStartTime] = useState("");
  const [shiftEndTime, setShiftEndTime] = useState("");
  const [shiftNotes, setShiftNotes] = useState("");
  const [savingShift, setSavingShift] = useState(false);

  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadData();
  }, [period]);

  useEffect(() => {
    loadShifts();
  }, [shiftFilterEmpId]);

  async function loadData() {
    setLoading(true);
    try {
      const [empData, sumData] = await Promise.all([
        api.employees.list(),
        api.employees.getAttendanceSummary(period),
      ]);
      setEmployees(empData);
      setSummary(sumData);
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  async function loadShifts() {
    setShiftsLoading(true);
    try {
      const params: any = {};
      if (shiftFilterEmpId !== "all") {
        params.employee_id = Number(shiftFilterEmpId);
      }
      const data = await api.employees.listShifts(params);
      setShifts(data || []);
    } catch {
      // Ignored
    } finally {
      setShiftsLoading(false);
    }
  }

  async function handleClockIn(empId: number) {
    try {
      await api.employees.clockIn(empId);
      showToast("شروع شیفت با موفقیت ثبت شد", "success");
      loadData();
      loadShifts();
    } catch (err: any) {
      showToast(err.message || "خطا در ثبت شروع شیفت", "error");
    }
  }

  async function handleClockOut(empId: number) {
    try {
      await api.employees.clockOut(empId);
      showToast("پایان شیفت با موفقیت ثبت شد", "info");
      loadData();
      loadShifts();
    } catch (err: any) {
      showToast(err.message || "خطا در ثبت پایان شیفت", "error");
    }
  }

  async function handleDeleteEmployee(empId: number, empName: string) {
    if (!confirm(`آیا از حذف کارمند "${empName}" اطمینان دارید؟`)) return;
    try {
      await api.employees.delete(empId);
      showToast(`کارمند "${empName}" با موفقیت حذف شد`, "info");
      loadData();
      loadShifts();
    } catch (err: any) {
      showToast(err.message || "خطا در حذف کارمند", "error");
    }
  }

  async function handleCreateEmployee(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api.employees.create({
        name,
        phone,
        username: username || undefined,
        password: password || undefined,
        role,
        notes: notes || undefined,
      });
      showToast(`کارمند "${name}" با موفقیت ثبت شد`, "success");
      setIsAddOpen(false);
      setName("");
      setPhone("");
      setUsername("");
      setPassword("");
      setNotes("");
      loadData();
    } catch (err: any) {
      showToast(err.message || "خطا در ثبت کارمند", "error");
    }
  }

  function openEditEmpModal(emp: any) {
    setEditingEmp(emp);
    setEditName(emp.name || "");
    setEditPhone(emp.phone || "");
    setEditUsername(emp.username || "");
    setEditRole(emp.role || "staff");
    setEditNotes(emp.notes || "");
    setEditIsActive(emp.is_active !== false);
  }

  async function handleUpdateEmployee(e: React.FormEvent) {
    e.preventDefault();
    if (!editingEmp) return;
    setSavingEmp(true);
    try {
      await api.employees.update(editingEmp.id, {
        name: editName,
        phone: editPhone,
        username: editUsername || undefined,
        role: editRole,
        notes: editNotes || undefined,
        is_active: editIsActive,
      });
      showToast(`مشخصات کارمند "${editName}" با موفقیت ویرایش شد`, "success");
      setEditingEmp(null);
      loadData();
      loadShifts();
    } catch (err: any) {
      showToast(err.message || "خطا در ویرایش مشخصات کارمند", "error");
    } finally {
      setSavingEmp(false);
    }
  }

  function openAccountModal(emp: any) {
    setAccountModalEmp(emp);
    setAccountUsername(emp.username || "");
    setAccountPassword("");
  }

  async function handleSaveAccount(e: React.FormEvent) {
    e.preventDefault();
    if (!accountModalEmp) return;
    if (!accountPassword || accountPassword.length < 4) {
      showToast("کلمه عبور باید حداقل ۴ نویسه باشد", "error");
      return;
    }
    setSavingAccount(true);
    try {
      await api.employees.setAccount(accountModalEmp.id, {
        username: accountUsername || accountModalEmp.username || undefined,
        password: accountPassword,
      });
      showToast(`نام کاربری و کلمه عبور برای "${accountModalEmp.name}" تنظیم شد`, "success");
      setAccountModalEmp(null);
      loadData();
    } catch (err: any) {
      showToast(err.message || "خطا در تنظیم حساب کاربری", "error");
    } finally {
      setSavingAccount(false);
    }
  }

  function openEditShiftModal(shift: any) {
    setEditingShift(shift);
    setShiftStartTime(toDatetimeLocalString(shift.start_time));
    setShiftEndTime(shift.end_time ? toDatetimeLocalString(shift.end_time) : "");
    setShiftNotes(shift.notes || "");
  }

  async function handleUpdateShift(e: React.FormEvent) {
    e.preventDefault();
    if (!editingShift) return;
    if (!shiftStartTime) {
      showToast("زمان شروع شیفت الزامی است", "error");
      return;
    }
    setSavingShift(true);
    try {
      const payload: any = {
        start_time: fromDatetimeLocalString(shiftStartTime),
        end_time: shiftEndTime ? fromDatetimeLocalString(shiftEndTime) : null,
        notes: shiftNotes || "",
      };
      await api.employees.updateShift(editingShift.id, payload);
      showToast("ساعات شیفت کاری با موفقیت ویرایش شد", "success");
      setEditingShift(null);
      loadShifts();
      loadData();
    } catch (err: any) {
      showToast(err.message || "خطا در ویرایش شیفت کاری", "error");
    } finally {
      setSavingShift(false);
    }
  }

  async function handleDeleteShift(shiftId: number, empName: string) {
    if (!confirm(`آیا از حذف شیفت کاری مربوط به "${empName}" اطمینان دارید؟`)) return;
    try {
      await api.employees.deleteShift(shiftId);
      showToast("شیفت کاری با موفقیت حذف شد", "info");
      loadShifts();
      loadData();
    } catch (err: any) {
      showToast(err.message || "خطا در حذف شیفت کاری", "error");
    }
  }

  function formatDateTimePersian(isoString?: string | null): string {
    if (!isoString) return "—";
    try {
      let iso = isoString.trim();
      if (!iso.endsWith("Z") && !/[+-]\d{2}:?\d{2}$/.test(iso)) {
        iso += "Z";
      }
      const d = new Date(iso);
      if (isNaN(d.getTime())) return isoString;
      const datePart = d.toLocaleDateString("fa-IR", { year: "numeric", month: "numeric", day: "numeric" });
      const timePart = d.toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" });
      return `${datePart}، ساعت ${timePart}`;
    } catch {
      return isoString || "—";
    }
  }

  const roleLabels: Record<string, string> = {
    admin: "مدیر کل",
    manager: "مدیر کافه",
    staff: "پرسنل / بازی‌یار",
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">مدیریت پرسنل و سامانه حضور و غیاب</h2>
          <p className="text-xs text-slate-500 mt-1">مدیریت مشخصات پرسنل، ویرایش نام کاربران، کنترل حساب‌ها و نظارت بر ورود و خروج شیفت‌ها</p>
        </div>
        {isMgmt && (
          <button
            onClick={() => setIsAddOpen(true)}
            className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
          >
            <span>➕</span> ثبت کارمند جدید
          </button>
        )}
      </div>

      {/* Attendance Summary Cards */}
      <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="font-black text-sm text-slate-900">گزارش ساعات کاری پرسنل</h3>
          <div className="flex bg-slate-100 p-1 rounded-xl gap-1">
            {[
              { id: "daily", label: "امروز" },
              { id: "weekly", label: "هفتگی" },
              { id: "monthly", label: "ماهانه" },
            ].map((p) => (
              <button
                key={p.id}
                onClick={() => setPeriod(p.id as any)}
                className={`px-3 py-1 text-xs font-bold rounded-lg transition-all ${
                  period === p.id ? "bg-white text-slate-900 shadow-2xs" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {summary && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 text-center">
              <div className="text-xs text-slate-500 font-bold">مجموع شیفت‌های ثبت‌شده</div>
              <div className="text-xl font-black text-slate-900 mt-1">
                {toPersianDigits(summary.total_shifts_count)} شیفت
              </div>
            </div>
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 text-center">
              <div className="text-xs text-slate-500 font-bold">مجموع ساعات کارکرد</div>
              <div className="text-xl font-black text-amber-900 mt-1">
                {toPersianDigits(summary.total_hours)} ساعت
              </div>
            </div>
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-200">
              <div className="text-xs text-slate-500 font-bold mb-2">تفکیک ساعات بر اساس پرسنل:</div>
              <div className="space-y-1 text-xs max-h-20 overflow-y-auto">
                {summary.employee_breakdown?.map((b: any, idx: number) => (
                  <div key={idx} className="flex justify-between text-slate-700">
                    <span>{b.name}:</span>
                    <span className="font-bold">{toPersianDigits(b.hours)} ساعت</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Employees List */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="p-4 border-b border-slate-100 flex justify-between items-center">
          <h3 className="font-black text-sm text-slate-900">فهرست پرسنل و کنترل حساب‌ها</h3>
          <span className="text-xs text-slate-400">{toPersianDigits(employees.length)} پرسنل</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-right text-xs">
            <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
              <tr>
                <th className="py-3.5 px-4">نام و نام خانوادگی</th>
                <th className="py-3.5 px-4">شماره تماس</th>
                <th className="py-3.5 px-4">نقش سازمانی</th>
                <th className="py-3.5 px-4">حساب کاربری ورود</th>
                <th className="py-3.5 px-4">وضعیت شیفت</th>
                <th className="py-3.5 px-4">زمان در شیفت</th>
                <th className="py-3.5 px-4 text-center">عملیات</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {employees.map((emp) => {
                const isClockedIn = !!emp.active_shift;
                return (
                  <tr key={emp.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4 font-black text-slate-900">
                      <div className="flex items-center gap-1.5">
                        <span>{emp.name}</span>
                        {emp.is_active === false && (
                          <span className="px-1.5 py-0.5 rounded text-[10px] bg-rose-50 text-rose-600 border border-rose-200 font-normal">غیرفعال</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3.5 px-4 font-mono text-slate-600">{toPersianDigits(emp.phone)}</td>
                    <td className="py-3.5 px-4">
                      <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-800">
                        {roleLabels[emp.role] || emp.role}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 font-mono">
                      {emp.username ? (
                        <span className="px-2 py-0.5 rounded-lg text-[11px] font-bold bg-amber-50 text-amber-900 border border-amber-200/60 flex items-center gap-1 w-fit">
                          <span>👤</span> {emp.username}
                        </span>
                      ) : (
                        <span className="text-slate-400 text-[11px]">بدون نام کاربری</span>
                      )}
                    </td>
                    <td className="py-3.5 px-4">
                      {isClockedIn ? (
                        <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 flex items-center gap-1.5 w-fit">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-600 animate-pulse" />
                          حاضر در شیفت
                        </span>
                      ) : (
                        <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-500">
                          غیرفعال
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 font-mono">
                      {isClockedIn && emp.active_shift?.start_time ? (
                        <LiveTimer startTime={emp.active_shift.start_time} className="text-emerald-700" />
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-center">
                      <div className="flex items-center justify-center gap-1.5 flex-wrap">
                        {isClockedIn ? (
                          <button
                            onClick={() => handleClockOut(emp.id)}
                            className="py-1 px-2.5 bg-rose-50 hover:bg-rose-100 text-rose-700 rounded-lg text-xs font-bold border border-rose-200 transition-colors"
                          >
                            ثبت خروج
                          </button>
                        ) : (
                          <button
                            onClick={() => handleClockIn(emp.id)}
                            className="py-1 px-2.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 rounded-lg text-xs font-bold border border-emerald-200 transition-colors"
                          >
                            ثبت ورود
                          </button>
                        )}
                        {isMgmt && (
                          <>
                            {/* Requirement 3: ویرایش نام و مشخصات پرسنل */}
                            <button
                              onClick={() => openEditEmpModal(emp)}
                              className="py-1 px-2 text-blue-700 hover:bg-blue-100 bg-blue-50 rounded-lg transition-colors border border-blue-200/80 font-bold flex items-center gap-1"
                              title="ویرایش نام و مشخصات کارمند"
                            >
                              <span>✏️</span> ویرایش نام
                            </button>
                            <button
                              onClick={() => openAccountModal(emp)}
                              className="py-1 px-2 text-amber-700 hover:bg-amber-100 bg-amber-50 rounded-lg transition-colors border border-amber-200/80 font-bold flex items-center gap-1"
                              title="تنظیم / تغییر کلمه عبور و یوزر ورود"
                            >
                              <span>🔑</span> رمز عبور
                            </button>
                            <button
                              onClick={() => handleDeleteEmployee(emp.id, emp.name)}
                              className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors"
                              title="حذف کارمند"
                            >
                              🗑️
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Requirement 4: سوابق تردد و مشاهده ورود و خروج شیفت‌ها با امکان ویرایش و حذف */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h3 className="font-black text-sm text-slate-900 flex items-center gap-2">
              <span>⏱️</span> مشاهده و مدیریت ورود و خروج شیفت‌ها
            </h3>
            <p className="text-[11px] text-slate-500 mt-0.5">
              مشاهده سوابق تردد پرسنل، ویرایش زمان ورود و خروج و حذف شیفت‌های ثبت‌شده
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-slate-700">
              <span>فیلتر پرسنل:</span>
              <select
                value={shiftFilterEmpId}
                onChange={(e) => setShiftFilterEmpId(e.target.value)}
                className="py-1.5 px-3 bg-slate-50 border border-slate-200 rounded-xl text-xs font-bold text-slate-800"
              >
                <option value="all">همه پرسنل</option>
                {employees.map((emp) => (
                  <option key={emp.id} value={String(emp.id)}>
                    {emp.name} ({roleLabels[emp.role] || emp.role})
                  </option>
                ))}
              </select>
            </div>
            <button
              onClick={() => {
                loadShifts();
                loadData();
              }}
              className="py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-colors flex items-center gap-1"
              title="تازه‌سازی لیست شیفت‌ها"
            >
              <span>🔄</span> بازخوانی
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          {shiftsLoading ? (
            <div className="p-8 text-center text-xs text-slate-400">در حال بارگذاری سوابق شیفت‌ها...</div>
          ) : shifts.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400">هیچ سابقه شیفتی یافت نشد</div>
          ) : (
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4">کارمند</th>
                  <th className="py-3 px-4">زمان ورود (شروع شیفت)</th>
                  <th className="py-3 px-4">زمان خروج (پایان شیفت)</th>
                  <th className="py-3 px-4">مدت کارکرد</th>
                  <th className="py-3 px-4">یادداشت</th>
                  {isMgmt && <th className="py-3 px-4 text-center">عملیات</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {shifts.map((shift) => {
                  const isActive = !shift.end_time;
                  return (
                    <tr key={shift.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3 px-4">
                        <div className="font-black text-slate-900">{shift.employee_name || "—"}</div>
                        <div className="text-[10px] text-slate-500">
                          {roleLabels[shift.employee_role] || shift.employee_role || "staff"}
                        </div>
                      </td>
                      <td className="py-3 px-4 font-mono text-slate-700">
                        {formatDateTimePersian(shift.start_time)}
                      </td>
                      <td className="py-3 px-4 font-mono">
                        {isActive ? (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 flex items-center gap-1.5 w-fit">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-600 animate-pulse" />
                            در حال شیفت
                          </span>
                        ) : (
                          <span className="text-slate-700">{formatDateTimePersian(shift.end_time)}</span>
                        )}
                      </td>
                      <td className="py-3 px-4">
                        {shift.duration_minutes ? (
                          <span className="font-bold text-amber-900 bg-amber-50 px-2 py-0.5 rounded border border-amber-200/50">
                            {formatDurationPersian(shift.duration_minutes)}
                          </span>
                        ) : isActive && shift.start_time ? (
                          <div className="text-emerald-700 font-mono font-bold">
                            <LiveTimer startTime={shift.start_time} />
                          </div>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-slate-600 max-w-xs truncate">
                        {shift.notes || "—"}
                      </td>
                      {isMgmt && (
                        <td className="py-3 px-4 text-center">
                          <div className="flex items-center justify-center gap-1.5">
                            <button
                              onClick={() => openEditShiftModal(shift)}
                              className="py-1 px-2.5 bg-amber-50 hover:bg-amber-100 text-amber-800 rounded-lg text-xs font-bold border border-amber-200/70 transition-colors flex items-center gap-1"
                              title="ویرایش ساعات شروع و پایان شیفت"
                            >
                              <span>✏️</span> ویرایش ساعت
                            </button>
                            <button
                              onClick={() => handleDeleteShift(shift.id, shift.employee_name || "")}
                              className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors"
                              title="حذف شیفت"
                            >
                              🗑️
                            </button>
                          </div>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Edit Shift Modal (Requirement 4) */}
      {editingShift && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-md w-full p-6 border border-slate-100">
            <h3 className="font-extrabold text-base text-slate-800 mb-1">ویرایش ساعات شیفت کاری</h3>
            <p className="text-xs text-slate-500 mb-4">
              کارمند: <strong className="text-slate-800">{editingShift.employee_name}</strong>
            </p>

            <form onSubmit={handleUpdateShift} className="space-y-4 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">زمان ورود (شروع شیفت):</label>
                <input
                  type="datetime-local"
                  required
                  value={shiftStartTime}
                  onChange={(e) => setShiftStartTime(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono"
                  dir="ltr"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block font-bold text-slate-700">زمان خروج (پایان شیفت):</label>
                  <button
                    type="button"
                    onClick={() => setShiftEndTime("")}
                    className="text-[11px] text-amber-700 hover:text-amber-900 font-bold"
                  >
                    خالی کردن (شیفت فعال و باز)
                  </button>
                </div>
                <input
                  type="datetime-local"
                  value={shiftEndTime}
                  onChange={(e) => setShiftEndTime(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono"
                  dir="ltr"
                />
                <p className="text-[10px] text-slate-400 mt-1">
                  در صورت خالی گذاشتن، شیفت به عنوان شیفت در حال جریان در نظر گرفته می‌شود.
                </p>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات و یادداشت شیفت:</label>
                <textarea
                  rows={2}
                  placeholder="توضیحات اختیاری..."
                  value={shiftNotes}
                  onChange={(e) => setShiftNotes(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditingShift(null)}
                  className="flex-1 py-2.5 font-bold text-slate-600 bg-slate-100 rounded-xl hover:bg-slate-200"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingShift}
                  className="flex-1 py-2.5 font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900 disabled:opacity-50"
                >
                  {savingShift ? "در حال ذخیره..." : "ذخیره ساعت شیفت"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Employee Modal (Requirement 3: ویرایش نام و مشخصات کاربران) */}
      {editingEmp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6 border border-slate-100">
            <h3 className="font-extrabold text-base text-slate-800 mb-1">ویرایش اطلاعات کارمند</h3>
            <p className="text-xs text-slate-500 mb-4">ویرایش نام، نام کاربری ورود، شماره تماس و دسترسی‌ها</p>

            <form onSubmit={handleUpdateEmployee} className="space-y-3.5 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام و نام خانوادگی:</label>
                <input
                  type="text"
                  required
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">نام کاربری ورود (Username):</label>
                <input
                  type="text"
                  placeholder="اختیاری یا نام کاربری لاگین"
                  value={editUsername}
                  onChange={(e) => setEditUsername(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono"
                  dir="ltr"
                />
                <p className="text-[10px] text-slate-400 mt-0.5">در صورت تغییر، نام کاربری حساب کاربری ورود نیز به‌روزرسانی می‌شود.</p>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">شماره همراه:</label>
                <input
                  type="text"
                  required
                  value={editPhone}
                  onChange={(e) => setEditPhone(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono"
                  dir="ltr"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">نقش سازمانی:</label>
                <select
                  value={editRole}
                  onChange={(e) => setEditRole(e.target.value as any)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                >
                  <option value="staff">پرسنل / بازی‌یار</option>
                  <option value="manager">مدیر کافه</option>
                  <option value="admin">مدیر کل</option>
                </select>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات و سمت:</label>
                <input
                  type="text"
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="flex items-center gap-2 pt-1">
                <input
                  type="checkbox"
                  id="editIsActive"
                  checked={editIsActive}
                  onChange={(e) => setEditIsActive(e.target.checked)}
                  className="rounded text-amber-800 focus:ring-amber-800"
                />
                <label htmlFor="editIsActive" className="font-bold text-slate-700 cursor-pointer">
                  حساب فعال است (امکان ثبت ورود و خروج شیفت)
                </label>
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditingEmp(null)}
                  className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingEmp}
                  className="flex-1 py-2 font-bold text-white bg-blue-700 rounded-xl hover:bg-blue-800 disabled:opacity-50"
                >
                  {savingEmp ? "در حال ذخیره..." : "ذخیره تغییرات"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Add Employee Modal */}
      {isAddOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6 border border-slate-100">
            <h3 className="font-extrabold text-base text-slate-800 mb-4">ثبت کارمند جدید</h3>
            <form onSubmit={handleCreateEmployee} className="space-y-3.5 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام و نام خانوادگی:</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: کیوان خرم"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">شماره همراه:</label>
                <input
                  type="text"
                  required
                  placeholder="0912xxxxxxx"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">نقش دسترسی:</label>
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value as any)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                >
                  <option value="staff">پرسنل / بازی‌یار</option>
                  <option value="manager">مدیر کافه</option>
                  <option value="admin">مدیر کل</option>
                </select>
              </div>

              {/* User & Password definition for Employee */}
              <div className="p-3 bg-amber-50/60 rounded-xl border border-amber-200/60 space-y-2">
                <div className="font-extrabold text-amber-950 flex items-center gap-1">
                  <span>🔐</span> تعریف حساب ورود به سامانه
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نام کاربری (Username):</label>
                  <input
                    type="text"
                    placeholder="مثلاً: keyvan"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl text-left font-mono"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">کلمه عبور (Password):</label>
                  <input
                    type="password"
                    placeholder="حداقل ۴ نویسه"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl text-left font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات و سمت:</label>
                <input
                  type="text"
                  placeholder="باریستا، راهنمای بازی، شیفت عصر و..."
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsAddOpen(false)}
                  className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  className="flex-1 py-2 font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900"
                >
                  ثبت کارمند
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Set/Change Password & Account Modal for Admin */}
      {accountModalEmp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6 border border-slate-100">
            <h3 className="font-extrabold text-base text-slate-800 mb-1">تعریف / تغییر کلمه عبور</h3>
            <p className="text-xs text-slate-500 mb-4">کارمند: {accountModalEmp.name}</p>

            <form onSubmit={handleSaveAccount} className="space-y-3.5 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام کاربری (Username):</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. armin_staff"
                  value={accountUsername}
                  onChange={(e) => setAccountUsername(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">کلمه عبور جدید (Password):</label>
                <input
                  type="password"
                  required
                  placeholder="حداقل ۴ نویسه"
                  value={accountPassword}
                  onChange={(e) => setAccountPassword(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono"
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setAccountModalEmp(null)}
                  className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingAccount}
                  className="flex-1 py-2 font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900 disabled:opacity-50"
                >
                  {savingAccount ? "در حال ثبت..." : "ذخیره کلمه عبور"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
