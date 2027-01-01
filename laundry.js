// منطق مستقل بخش ماشین لباس‌شویی
// وابستگی‌های عمومی مانند api، $، showNotice و loadStudentData در app.js تعریف شده‌اند.
const machineNames = ["ماشین ۱", "ماشین ۲", "ماشین ۳"];

function paintMachineStatus(machine, state, slotText = "") {
  document.querySelectorAll(`[data-machine-status="${machine}"]`).forEach(card => {
    // Green and orange are intentionally not used. Only an admin-marked
    // out-of-service machine receives the red offline state.
    card.classList.remove("free", "busy", "offline", "normal");
    card.classList.add(state === "offline" ? "offline" : "normal");
    const label = card.querySelector(".machine-state-label");
    const labels = {free:"خالی", busy:"رزرو شده", offline:"خراب / خارج از دسترس"};
    if (label) label.textContent = state === "busy" && slotText ? `رزرو شده (${slotText})` : labels[state];
    const icon = card.querySelector("i");
    if (icon) icon.textContent = state === "offline" ? "×" : "";
    const small = card.querySelector("small");
    if (small && card.classList.contains("select-machine")) {
      small.textContent = state === "offline" ? "این ماشین توسط مدیر خراب اعلام شده است" : state === "busy" && slotText
        ? `این بازه (${slotText}) رزرو شده است`
        : "برای مشاهده زمان‌های آزاد کلیک کنید";
    }
    if (card.classList.contains("select-machine")) card.disabled = state === "offline";
  });
}

async function resetMachineStatuses() {
  try {
    const rows = await api("/api/machines");
    rows.forEach(m => paintMachineStatus(m.name, m.out_of_service ? "offline" : "free"));
  } catch {
    machineNames.forEach(machine => paintMachineStatus(machine, "free"));
  }
}

// Each machine is occupied only for the exact date/time slot; offline machines stay red.
async function refreshMachineStatuses(date, slot) {
  if (!date || !slot) {
    await resetMachineStatuses();
    return;
  }
  await Promise.all(machineNames.map(async machine => {
    try {
      const duration = $("durationMinutes")?.value || "60";
      const result = await api(`/api/availability?wash_date=${encodeURIComponent(date)}&machine=${encodeURIComponent(machine)}&duration_minutes=${duration}`);
      if (result.out_of_service) paintMachineStatus(machine, "offline");
      else {
        const found = result.slots.find(item => item.time === slot);
        paintMachineStatus(machine, found && !found.available ? "busy" : "free", slot);
      }
    } catch { paintMachineStatus(machine, "free"); }
  }));
}

function selectMachine(machine) {
  selectedMachineName = machine;
  $("selectedMachine").value = machine;
  $("selectedMachineTitle").textContent = `رزرو ${machine === "ماشین ۱" ? "لباسشویی شماره ۱" : machine === "ماشین ۲" ? "لباسشویی شماره ۲" : "لباسشویی شماره ۳"}`;
  $("selectedMachinePanel").classList.remove("hidden");
  document.querySelectorAll(".select-machine").forEach(card => {
    card.classList.toggle("chosen", card.dataset.machine === machine);
  });
  updateSlots();
  $("selectedMachinePanel").scrollIntoView({behavior:"smooth",block:"start"});
}
document.querySelectorAll(".select-machine").forEach(card => {
  card.addEventListener("click", () => selectMachine(card.dataset.machine));
});

const persianMonths = ["فروردین","اردیبهشت","خرداد","تیر","مرداد","شهریور","مهر","آبان","آذر","دی","بهمن","اسفند"];
const weekdays = ["ش","ی","د","س","چ","پ","ج"];
function renderCalendar() {
  $("monthLabel").textContent = `${persianMonths[calendarMonth-1]} ${String(calendarYear).replace(/[0-9]/g, d => "۰۱۲۳۴۵۶۷۸۹"[Number(d)])}`;
  $("jalaliCalendar").innerHTML = "";
  weekdays.forEach(w => {
    const el = document.createElement("div"); el.className = "weekday"; el.textContent = w; $("jalaliCalendar").appendChild(el);
  });
  api(`/api/calendar?year=${calendarYear}&month=${calendarMonth}`).then(data => {
    for(let i=0;i<data.offset;i++) {
      const blank=document.createElement("div"); blank.className="empty"; $("jalaliCalendar").appendChild(blank);
    }
    data.days.forEach(day => {
      const btn=document.createElement("button"); btn.type="button"; btn.className="day";
      btn.textContent=day.day.toLocaleString("fa-IR"); btn.disabled=!day.enabled;
      if(day.gregorian===selectedDate) btn.classList.add("selected");
      btn.onclick=()=>{selectedDate=day.gregorian; $("washDate").value=selectedDate; $("selectedDateLabel").textContent=`تاریخ انتخاب‌شده: ${day.day.toLocaleString("fa-IR")} ${persianMonths[calendarMonth-1]} ${calendarYear.toLocaleString("fa-IR")}`; renderCalendar(); updateSlots();};
      $("jalaliCalendar").appendChild(btn);
    });
  }).catch(err=>showNotice(err.message));
}
$("prevMonth").onclick=()=>{if(calendarMonth===1){calendarMonth=12;calendarYear--;}else calendarMonth--;renderCalendar();};
$("nextMonth").onclick=()=>{if(calendarMonth===12){calendarMonth=1;calendarYear++;}else calendarMonth++;renderCalendar();};

async function updateSlots() {
  const date = $("washDate").value;
  const machine = $("selectedMachine").value;
  const select = $("timeSlot");
  const previousSlot = select.value;
  select.innerHTML = "";
  if (!date) {
    select.add(new Option("ابتدا تاریخ را انتخاب کنید", ""));
    resetMachineStatuses();
    return;
  }
  try {
    const duration = $("durationMinutes").value || "60";
    const d = await api(`/api/availability?wash_date=${encodeURIComponent(date)}&machine=${encodeURIComponent(machine)}&duration_minutes=${duration}`);
    d.slots.forEach(item => {
      const option = new Option(`${item.time} - ${item.available ? "خالی" : "پر"}`, item.time);
      option.disabled = !item.available;
      select.add(option);
    });
    if (previousSlot) {
      const stillThere = [...select.options].find(option => option.value === previousSlot);
      if (stillThere) select.value = previousSlot;
    }
    await refreshMachineStatuses(date, select.value);
  } catch(err) {
    showNotice(err.message);
    select.add(new Option("زمانی در دسترس نیست", ""));
    resetMachineStatuses();
  }
}
$("timeSlot").addEventListener("change", () => {
  refreshMachineStatuses($("washDate").value, $("timeSlot").value);
});
$("durationMinutes").addEventListener("change", updateSlots);

$("bookingForm").addEventListener("submit",async e=>{
  e.preventDefault();
  const d=formObject(e.target); d.load_kg=Number(d.load_kg);
  d.liquid_units = d.liquid_need === "yes" ? Number(d.liquid_units || 1) : 0;
  delete d.liquid_need;
  if(!d.wash_date) return showNotice("لطفاً تاریخ شمسی را انتخاب کنید.");
  const bookedDate = d.wash_date;
  const bookedSlot = d.time_slot;
  const bookedMachine = d.machine;
  try {
    const r=await api("/api/bookings",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(d)});
    showNotice(d.liquid_units ? r.message + "؛ درخواست مایع ثبت شد اما پرداخت تا اتصال درگاه بانکی در انتظار است." : r.message);
    e.target.reset(); updateLiquidPrice();
    selectedDate = bookedDate;
    selectedMachineName = bookedMachine;
    $("selectedMachine").value = bookedMachine;
    $("washDate").value = bookedDate;
    renderCalendar();
    await loadStudentData();
    await loadSharedBookings();
    await updateSlots();
    // Display the result for the just-booked time: only this machine becomes full.
    await refreshMachineStatuses(bookedDate, bookedSlot);
    const bookedOption = [...$("timeSlot").options].find(option => option.value === bookedSlot);
    if (bookedOption) $("timeSlot").value = bookedSlot;
  } catch(err) {
    showNotice(err.message);
    await updateSlots();
  }
});
function updateLiquidPrice(){
  const need = $("liquidNeed").value === "yes";
  $("liquidUnitsWrap").classList.toggle("hidden", !need);
  const units = need ? Number($("liquidUnits").value || 1) : 0;
  $("liquidPrice").textContent = `هزینه مایع: ${(units * 15000).toLocaleString("fa-IR")} تومان`;
  $("liquidPayButton").classList.toggle("hidden", !need);
}
$("liquidNeed").addEventListener("change", updateLiquidPrice);
$("liquidUnits").addEventListener("change", updateLiquidPrice);
$("liquidPayButton").addEventListener("click", () => showNotice("درگاه بانکی هنوز به سامانه متصل نشده است؛ برای پرداخت واقعی باید اطلاعات پذیرنده و کلیدهای درگاه ارائه شود."));
updateLiquidPrice();

async function loadSharedBookings() {
  const body = $("sharedBookingRows");
  if (!body) return;
  body.innerHTML = "";
  try {
    const rows = await api("/api/bookings/shared");
    if (!rows.length) { body.innerHTML = '<tr><td colspan="5">هنوز رزروی ثبت نشده است.</td></tr>'; return; }
    rows.forEach(b => {
      const tr = document.createElement("tr");
      [b.machine, b.jalali_date, b.time_slot, `${b.duration_minutes} دقیقه`, b.status].forEach(value => {
        const td = document.createElement("td"); td.textContent = value ?? "—"; tr.appendChild(td);
      });
      body.appendChild(tr);
    });
  } catch (err) { body.innerHTML = '<tr><td colspan="5">دریافت جدول رزروها با خطا روبه‌رو شد.</td></tr>'; }
}

resetMachineStatuses();
