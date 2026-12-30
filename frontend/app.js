const $ = id => document.getElementById(id);
const notice = $("notice");
let noticeTimer, calendarYear = 1405, calendarMonth = 9, selectedDate = "", selectedMachineName = "ماشین ۱", currentUser = null;

function showNotice(message) {
  notice.textContent = message;
  notice.style.display = "block";
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => notice.style.display = "none", 4200);
}
async function api(url, options = {}) {
  const response = await fetch(url, {credentials:"same-origin", ...options});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "خطایی رخ داد.");
  return data;
}
const formObject = form => Object.fromEntries(new FormData(form).entries());

function showAuth(which) {
  $("auth").classList.remove("hidden");
  $("loginCard").classList.toggle("hidden", which !== "login");
  $("registerCard").classList.toggle("hidden", which !== "register");
  $("forgotCard").classList.toggle("hidden", which !== "forgot");
  $("auth").scrollIntoView({behavior:"smooth",block:"center"});
}
$("showLogin").onclick = () => showAuth("login");
$("showRegister").onclick = () => showAuth("register");
$("switchRegister").onclick = () => showAuth("register");
$("switchLogin").onclick = () => showAuth("login");
$("showForgot").onclick = () => showAuth("forgot");
$("backToLogin").onclick = () => showAuth("login");

function showStudentPage(page) {
  const pages = ["serviceChoice","laundryPage","roomServicesPage","repairsPage","requestPage"];
  const active = {choice:"serviceChoice",laundry:"laundryPage",room:"roomServicesPage",repairs:"repairsPage",request:"requestPage"}[page] || "serviceChoice";
  pages.forEach(id => $(id).classList.toggle("hidden", id !== active));
  // The dashboard welcome panel is shown only on the service chooser, not inside a selected service.
  const welcome = document.querySelector("#dashboard > .welcome-panel");
  if (welcome) welcome.classList.toggle("hidden", page !== "choice");
  const target = $(active);
  if (target) target.scrollIntoView({behavior:"smooth",block:"start"});
}
function showStandalonePage(page) {
  ["dashboard", "trackingPage", "supportPage", "auth"].forEach(id => $(id).classList.add("hidden"));
  if (page === "home") {
    $("landingHero").classList.remove("hidden");
    $("auth").classList.add("hidden");
    $("trackingPage").classList.add("hidden");
    $("supportPage").classList.add("hidden");
    window.scrollTo({top:0,behavior:"smooth"});
    return;
  }
  $("landingHero").classList.add("hidden");
  if (page === "services" || page === "laundry") {
    if (!requireStudentSession()) { $("landingHero").classList.remove("hidden"); showAuth("login"); return; }
    $("dashboard").classList.remove("hidden");
    showStudentPage(page === "laundry" ? "laundry" : "choice");
    return;
  }
  if (page === "tracking") {
    if (!requireStudentSession()) { $("landingHero").classList.remove("hidden"); showAuth("login"); return; }
    $("trackingPage").classList.remove("hidden");
    loadStudentData();
    $("trackingPage").scrollIntoView({behavior:"smooth",block:"start"});
    return;
  }
  if (page === "support") {
    $("supportPage").classList.remove("hidden");
    renderSupportMessages();
    $("supportPage").scrollIntoView({behavior:"smooth",block:"start"});
  }
}
$("navHome").onclick = () => showStandalonePage("home");
$("navServices").onclick = () => showStandalonePage("services");

// این دو شناسه مربوط به میان‌برهای قدیمی صفحه اصلی بودند و در طراحی فعلی وجود ندارند.
// نبودن آن‌ها نباید اجرای بقیه فایل جاوااسکریپت و فرم ورود را متوقف کند.
const featureLaundry = $("featureLaundry");
if (featureLaundry) {
  featureLaundry.onclick = () => showStandalonePage("laundry");
  featureLaundry.addEventListener("keydown", e => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      featureLaundry.click();
    }
  });
}
const featureTracking = $("featureTracking");
if (featureTracking) {
  featureTracking.onclick = () => showStandalonePage("tracking");
  featureTracking.addEventListener("keydown", e => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      featureTracking.click();
    }
  });
}
$("navSupport").onclick = () => showStandalonePage("support");
let requestReturnPage = "room";
let selectedPublicArea = "";
function openRequestForm(type, returnPage, publicArea="") {
  requestReturnPage = returnPage;
  selectedPublicArea = publicArea;
  requestTypeSelect.value = type;
  $("requestFormTitle").textContent = type === "صورت‌جلسه تحویل اتاق" ? "صورت‌جلسه تحویل اتاق" :
    type === "کمبود وسیله" ? "ثبت کمبود وسایل اتاق" :
    type === "تعمیرات داخل اتاق" ? "ثبت تعمیرات داخل اتاق" :
    (publicArea ? `ثبت تعمیرات ${publicArea}` : "ثبت تعمیرات بخش عمومی");
  // The area is already known from the selected card; don't ask the student to select it again.
  $("publicArea").value = publicArea;
  $("publicAreaLabel").classList.add("hidden");
  const isPublicAreaRequest = type === "تعمیرات بخش عمومی" && Boolean(publicArea);
  const hideLocation = isPublicAreaRequest || ["صورت‌جلسه تحویل اتاق", "تعمیرات داخل اتاق", "کمبود وسیله"].includes(type);
  $("requestLocationLabel").classList.toggle("hidden", hideLocation);
  $("requestLocation").required = !hideLocation;
  // The selected public-area name is stored automatically; the other requested forms need no location.
  $("requestLocation").value = isPublicAreaRequest ? publicArea : "";
  $("requestLocation").placeholder = "مثلاً شماره اتاق یا محل خرابی";
  const intro = $("requestIntro");
  intro.textContent = type === "کمبود وسیله" ? "درخواست کمبود وسایل اتاق و وضعیت آن." :
    type === "صورت‌جلسه تحویل اتاق" ? "ثبت وضعیت وسایل و تجهیزات اتاق هنگام تحویل." :
    type === "تعمیرات داخل اتاق" ? "ثبت خرابی‌ها و درخواست تعمیرات داخل اتاق." :
    "ثبت درخواست تعمیرات در بخش عمومی خوابگاه.";
  toggleInventorySection();
  showStudentPage("request");
}
function requireStudentSession() {
  if (!currentUser || currentUser.role === "admin") {
    showNotice(currentUser?.role === "admin" ? "این بخش برای حساب دانشجویی در دسترس است." : "برای استفاده از خدمات، ابتدا وارد حساب دانشجویی شوید.");
    return false;
  }
  return true;
}
$("goLaundry").onclick = () => { if (requireStudentSession()) showStudentPage("laundry"); };
$("goRoomServices").onclick = () => { if (requireStudentSession()) showStudentPage("room"); };
$("goRepairs").onclick = () => { if (requireStudentSession()) showStudentPage("repairs"); };
$("backFromLaundry").onclick = () => showStudentPage("choice");
$("backFromRoomServices").onclick = () => showStudentPage("choice");
$("backFromRepairs").onclick = () => showStudentPage("choice");
$("backFromRequest").onclick = () => showStudentPage(requestReturnPage);
document.querySelectorAll("[data-room-request]").forEach(button => {
  button.addEventListener("click", async () => {
    if (button.dataset.roomRequest === "صورت‌جلسه تحویل اتاق") {
      try { const state = await api("/api/handover/status"); if (!state.active) { showNotice("مهلت ثبت صورت‌جلسه تحویل اتاق در حال حاضر فعال نیست."); return; } }
      catch (err) { showNotice(err.message); return; }
    }
    openRequestForm(button.dataset.roomRequest, "room");
  });
});
document.querySelectorAll("[data-public-area]").forEach(button => {
  button.addEventListener("click", () => openRequestForm("تعمیرات بخش عمومی", "repairs", button.dataset.publicArea));
});

function showLoggedIn(user) {
  currentUser = user;
  $("auth").classList.add("hidden");
  $("landingHero").classList.add("hidden");
  $("dashboard").classList.remove("hidden");
  $("logoutBtn").classList.remove("hidden");
  $("welcomeText").textContent = `سلام ${user.full_name}`;
  $("studentPanel").classList.toggle("hidden", user.role === "admin");
  $("adminPanel").classList.toggle("hidden", user.role !== "admin");
  $("dashboard").scrollIntoView({behavior:"smooth"});
  if (user.role === "admin") loadAdmin();
  else {
    showStudentPage("choice");
    renderCalendar();
    loadStudentData();
  }
}
$("registerForm").addEventListener("submit", async e => {
  e.preventDefault();
  const form = e.currentTarget;
  const values = formObject(form);
  values.student_number = String(values.student_number || "").trim();
  try {
    const d = await api("/api/register", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(values)
    });
    // ثبت‌نام فقط حساب می‌سازد؛ ورود باید با اقدام جداگانه خود دانشجو انجام شود.
    form.reset();
    currentUser = null;
    $("dashboard").classList.add("hidden");
    $("logoutBtn").classList.add("hidden");
    $("auth").classList.add("hidden");
    $("landingHero").classList.remove("hidden");
    window.scrollTo({top:0, behavior:"smooth"});
    showNotice(d.message || "ثبت‌نام با موفقیت انجام شد. اکنون روی «ورود دانشجو» بزنید و با شماره دانشجویی و رمز عبور وارد شوید.");
  } catch(err) {
    showNotice(err.message || "ثبت‌نام انجام نشد.");
  }
});
$("forgotForm").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    const d = await api("/api/forgot-password", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(formObject(e.target))});
    showNotice(d.message); e.target.reset(); showAuth("login");
  } catch(err) { showNotice(err.message); }
});
$("loginForm").addEventListener("submit", async e => {
  e.preventDefault();
  const form = e.currentTarget;
  const submitButton = form.querySelector('button[type="submit"]');
  const oldText = submitButton.textContent;
  submitButton.disabled = true;
  submitButton.textContent = "در حال ورود...";
  try {
    const values = formObject(form);
    values.student_number = String(values.student_number || "").trim();
    const d = await api("/api/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(values)
    });
    if (!d.user || !d.user.id) throw new Error("ورود تأیید شد اما اطلاعات حساب دریافت نشد؛ صفحه را تازه‌سازی کنید.");
    showLoggedIn(d.user);
    showNotice(d.message || "ورود موفق بود.");
  } catch(err) {
    showNotice(err.message || "ورود انجام نشد. اتصال سرور و اطلاعات ورود را بررسی کنید.");
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = oldText;
  }
});
$("logoutBtn").onclick = async () => {
  try {
    await api("/api/logout",{method:"POST"});
    currentUser = null;
    $("dashboard").classList.add("hidden");
    $("trackingPage").classList.add("hidden");
    $("supportPage").classList.add("hidden");
    $("logoutBtn").classList.add("hidden");
    $("landingHero").classList.remove("hidden");
    $("auth").classList.add("hidden");
    $("trackingPage").classList.add("hidden");
    $("supportPage").classList.add("hidden");
    window.scrollTo({top:0,behavior:"smooth"});
    showNotice("از سامانه خارج شدید.");
  } catch(err) { showNotice(err.message); }
};


const supportMessage = $("supportMessage");
function supportWords(value){return value.trim()?value.trim().split(/\s+/).length:0;}
async function renderSupportMessages(){
  const root=$("supportMessages");
  root.innerHTML="";
  const welcome=document.createElement("div"); welcome.className="support-welcome";
  welcome.textContent="سلام! اگر درباره خدمات خوابگاه یا کار با سامانه پرسشی دارید، پیام خود را ارسال کنید.";
  root.appendChild(welcome);
  if(!currentUser){root.scrollTop=root.scrollHeight;return;}
  try{
    const saved=await api("/api/support/messages");
    saved.forEach(item=>{const bubble=document.createElement("div");bubble.className="support-bubble";bubble.textContent=item.message;const stamp=document.createElement("small");stamp.className="support-stamp";stamp.textContent=new Date(item.created_at).toLocaleString("fa-IR");bubble.appendChild(stamp);root.appendChild(bubble);if(item.admin_reply){const reply=document.createElement("div");reply.className="support-reply";const heading=document.createElement("b");heading.textContent="پاسخ پشتیبانی";const text=document.createElement("p");text.textContent=item.admin_reply;const replyTime=document.createElement("small");replyTime.className="support-stamp";replyTime.textContent=item.replied_at?new Date(item.replied_at).toLocaleString("fa-IR"):"";reply.append(heading,text,replyTime);root.appendChild(reply);}});
  }catch(err){showNotice(err.message);}
  root.scrollTop=root.scrollHeight;
}
supportMessage.addEventListener("input",()=>{
  const count=supportWords(supportMessage.value); $("supportWordCount").textContent=`${count.toLocaleString("fa-IR")} از ۲۰۰ کلمه`;
  $("supportWordCount").classList.toggle("over-limit",count>200);
});
$("supportForm").addEventListener("submit",async e=>{
  e.preventDefault(); const message=supportMessage.value.trim();
  if(!message) return;
  if(supportWords(message)>200){showNotice("پیام پشتیبانی نباید بیشتر از ۲۰۰ کلمه باشد.");return;}
  if(!currentUser){showNotice("برای ارسال پیام پشتیبانی ابتدا وارد حساب دانشجویی شوید.");return;}
  try{
    const result=await api("/api/support/messages",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message})});
    supportMessage.value=""; $("supportWordCount").textContent="۰ از ۲۰۰ کلمه"; await renderSupportMessages(); showNotice(result.message);
  }catch(err){showNotice(err.message);}
});
renderSupportMessages();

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

// فهرست مستقل وسایل برای هر نوع درخواست؛ سایر بخش‌های سایت بدون تغییر می‌مانند.
const requestTypeSelect = $("requestType");
const inventorySection = $("inventorySection");
const inventoryRows = $("inventoryRows");
const requestDescription = $("requestDescription");
const wordCounter = $("wordCounter");
const handoverItems = [
  "کمد (۱ عدد)", "تخت دو نفره (۳ تخت)", "یخچال (۱ عدد)",
  "جاکفشی (۱ عدد)", "سطل زباله (۱ عدد)", "فرش (۱ عدد)",
  "روفرشی (۱ عدد)", "میله جالباسی (۱ عدد)", "جا ظرفی (۱ عدد)",
  "خاک‌انداز (۱ عدد)"
];
const shortageItems = [
  "تخت دو نفره (۳ عدد)", "فرش", "روفرشی", "جارو دستی", "خاک‌انداز",
  "جا ظرفی", "میز مطالعه", "صندلی (۴ عدد)", "لامپ (۲ عدد)",
  "جاکفشی", "کمد (۶ عدد)", "میله جالباسی"
];
function bindInventoryRows(){
  inventoryRows.querySelectorAll("tr").forEach(row=>{
    row.querySelectorAll('input[type="radio"]').forEach(radio=>radio.addEventListener("change",()=>{
      if(!radio.checked) return;
      const extra=row.querySelector(".item-extra");
      extra.classList.toggle("hidden", !["خراب", "موجود نیست"].includes(radio.value));
      row.querySelector(".item-note").placeholder = radio.value === "خراب" ? "نوع خرابی و توضیحات" : "توضیح (اختیاری)";
    }));
  });
}
function renderInventoryRows(items){
  inventoryRows.innerHTML = items.map((name,i)=>`<tr data-item="${name}">
    <td>${i+1}</td><td>${name}</td>
    <td><input type="radio" name="status_${i}" value="سالم" required></td>
    <td><input type="radio" name="status_${i}" value="خراب"></td>
    <td><input type="radio" name="status_${i}" value="موجود نیست"></td>
    <td><div class="item-extra hidden"><input class="item-note" placeholder="توضیحات وضعیت یا خرابی"><input class="item-photo" type="file" accept="image/*" aria-label="بارگذاری عکس"></div></td>
  </tr>`).join("");
  bindInventoryRows();
}
function toggleInventorySection(){
  const type=requestTypeSelect.value;
  const enabled=["صورت‌جلسه تحویل اتاق", "کمبود وسیله"].includes(type);
  inventorySection.classList.toggle("hidden",!enabled);
  if(type === "صورت‌جلسه تحویل اتاق") renderInventoryRows(handoverItems);
  else if(type === "کمبود وسیله") renderInventoryRows(shortageItems);
  else inventoryRows.innerHTML="";
  const isRepair=["تعمیرات داخل اتاق", "تعمیرات بخش عمومی"].includes(type);
  requestDescription.maxLength=4000;
  wordCounter.textContent=isRepair ? "حداکثر ۲۰۰ کلمه برای شرح تعمیرات" : "شرح درخواست را وارد کنید.";
}
requestTypeSelect.addEventListener("change",toggleInventorySection);
toggleInventorySection();
function wordCount(value){ return value.trim() ? value.trim().split(/\s+/).length : 0; }

$("requestForm").addEventListener("submit",async e=>{
  e.preventDefault();
  try {
    const formData=new FormData(e.target);
    if(requestTypeSelect.value === "تعمیرات بخش عمومی") {
      const area = selectedPublicArea;
      if(!area) throw new Error("لطفاً ابتدا یکی از بخش‌های عمومی را انتخاب کنید.");
      // Keep the selected area in the stored request while hiding redundant location inputs.
      formData.set("location", area);
    }
    const isInventory = ["صورت‌جلسه تحویل اتاق", "کمبود وسیله"].includes(requestTypeSelect.value);
    const isRepair = ["تعمیرات داخل اتاق", "تعمیرات بخش عمومی"].includes(requestTypeSelect.value);
    if(isRepair && wordCount(requestDescription.value) > 200)
      throw new Error("شرح درخواست تعمیرات نباید بیشتر از ۲۰۰ کلمه باشد.");
    if(isInventory){
      const inventory=[]; const photos=[];
      document.querySelectorAll(".inventory-table tbody tr").forEach(row=>{
        const selected=row.querySelector('input[type="radio"]:checked');
        if(!selected) throw new Error("لطفاً وضعیت همه وسایل را مشخص کنید.");
        const entry={name:row.dataset.item,status:selected.value,note:row.querySelector(".item-note").value.trim()};
        const photo=row.querySelector(".item-photo").files[0];
        if(selected.value==="خراب" && photo){entry.photo_index=photos.length;photos.push(photo);}
        inventory.push(entry);
      });
      formData.set("inventory_json",JSON.stringify(inventory));
      photos.forEach(photo=>formData.append("inventory_photos",photo));
    }
    const r=await api("/api/requests",{method:"POST",body:formData});
    showNotice(r.message); e.target.reset();
    document.querySelectorAll(".item-extra").forEach(x=>x.classList.add("hidden"));
    toggleInventorySection(); loadStudentData();
  } catch(err) { showNotice(err.message); }
});

async function cancelItem(url, confirmText) {
  if(!confirm(confirmText)) return;
  try { const r=await api(url,{method:"POST"}); showNotice(r.message); await loadStudentData(); await updateSlots(); }
  catch(err) { showNotice(err.message); }
}
async function loadStudentData() {
  try {
    const [bookings,requests]=await Promise.all([api("/api/bookings"),api("/api/requests")]);
    $("myBookings").innerHTML=""; $("myRequests").innerHTML="";
    bookings.forEach(b=>{
      const div=document.createElement("div"); div.className="record";
      div.innerHTML=`<b>${b.machine}</b> | ${b.jalali_date}<br>شروع: ${b.time_slot} | مدت: ${b.duration_minutes || 120} دقیقه<br>${b.program}، ${b.load_kg} کیلوگرم<br>مایع: ${b.liquid_units ? `${b.liquid_units} واحد - ${(b.liquid_units*15000).toLocaleString("fa-IR")} تومان (در انتظار اتصال درگاه)` : "نیاز ندارد"}<br>وضعیت: <span class="status">${b.status}</span>`;
      if(b.notice){const notice=document.createElement("p");notice.className="booking-notice";notice.textContent=b.notice;div.appendChild(notice);}
      if(b.status!=="لغوشده" && b.date>=new Date().toISOString().slice(0,10)) {
        const actions=document.createElement("div"); actions.className="record-actions";
        const btn=document.createElement("button"); btn.className="btn-danger btn-small"; btn.textContent="لغو رزرو";
        btn.onclick=()=>cancelItem(`/api/bookings/${b.id}/cancel`,"از لغو این رزرو مطمئن هستید؟ پس از لغو، زمان آن برای دیگران آزاد می‌شود.");
        actions.appendChild(btn); div.appendChild(actions);
      }
      $("myBookings").appendChild(div);
    });
    requests.forEach(r=>{
      const div=document.createElement("div"); div.className="record";
      const p=document.createElement("div");
      p.innerHTML=`<b>درخواست ${r.id}: ${r.type}</b><br>محل: ${r.location}<br>${r.description}<br>وضعیت: <span class="status">${r.status}</span>${r.appointment_at?`<br>زمان مراجعه: ${r.appointment_at.replace("T"," ").slice(0,16)}`:""}`;
      div.appendChild(p);
      if(r.image_url){const a=document.createElement("a");a.href=r.image_url;a.target="_blank";a.textContent="مشاهده تصویر";div.appendChild(a);}
      if(r.inventory?.length){const report=document.createElement("div");report.className="inventory-report";report.innerHTML="<b>گزارش وضعیت وسایل اتاق</b>";r.inventory.forEach(it=>{const line=document.createElement("p");line.textContent=`${it.name}: ${it.status}${it.note?" — توضیحات: "+it.note:""}`;report.appendChild(line);if(it.image_url){const a=document.createElement("a");a.href=it.image_url;a.target="_blank";a.textContent="مشاهده عکس خرابی";report.appendChild(a);}});div.appendChild(report);}
      if(!["لغوشده","انجام شده","درخواست لغو"].includes(r.status)) {
        const actions=document.createElement("div"); actions.className="record-actions";
        const btn=document.createElement("button"); btn.className="btn-danger btn-small"; btn.textContent="لغو درخواست";
        btn.onclick=()=>cancelItem(`/api/requests/${r.id}/cancel`,"آیا از لغو این درخواست مطمئن هستید؟");
        actions.appendChild(btn); div.appendChild(actions);
      }
      $("myRequests").appendChild(div);
    });
    if(!bookings.length) $("myBookings").textContent="هنوز رزروی ثبت نکرده‌اید.";
    if(!requests.length) $("myRequests").textContent="هنوز درخواستی ثبت نکرده‌اید.";
  } catch(err) { showNotice(err.message); }
}
$("activateHandover").onclick = async () => {
  try { const result = await api("/api/admin/handover/activate", {method:"POST"}); showNotice(result.message); await loadAdmin(); }
  catch (err) { showNotice(err.message); }
};

async function loadAdmin() {
  try {
    const d=await api("/api/admin/overview");
    const handover = await api("/api/handover/status");
    $("handoverAdminStatus").textContent = handover.active ? `فعال تا ${new Date(handover.expires_at).toLocaleString("fa-IR")}` : "غیرفعال؛ برای فعال‌سازی روی دکمه بزنید.";
    ["adminBookings","adminRoomRequests","adminRepairRequests","adminMachines","adminSupportMessages"].forEach(id=>$(id).innerHTML="");
    (d.machines || []).forEach(m=>{
      const div=document.createElement("div"); div.className="record machine-admin-row";
      const title=document.createElement("div"); title.innerHTML=`<b>${m.name}</b><br>وضعیت فعلی: ${m.out_of_service ? "خارج از دسترس" : "فعال"}`;
      const sel=document.createElement("select");
      [["فعال","فعال"],["خارج از دسترس","خارج از دسترس"]].forEach(([v,t])=>sel.add(new Option(t,v,v===(m.out_of_service?"خارج از دسترس":"فعال"),v===(m.out_of_service?"خارج از دسترس":"فعال"))));
      const save=document.createElement("button"); save.className="btn-primary btn-small"; save.textContent="ثبت وضعیت ماشین";
      save.onclick=async()=>{try{const r=await api(`/api/admin/machines/${encodeURIComponent(m.name)}/status`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({status:sel.value})});showNotice(r.message);await loadAdmin();await resetMachineStatuses();renderCalendar();}catch(e){showNotice(e.message);}};
      div.append(title,sel,save); $("adminMachines").appendChild(div);
    });
    d.bookings.forEach(b=>{
      const div=document.createElement("div"); div.className="record";
      const title=document.createElement("div"); title.innerHTML=`<b>${b.student}</b> (${b.student_number})، اتاق ${b.room}<br>${b.machine} | ${b.jalali_date} | ساعت ${b.time}<br>${b.program} | وضعیت: ${b.status}`;
      if(b.notice){const note=document.createElement("p");note.className="booking-notice";note.textContent=b.notice;div.appendChild(note);}
      const sel=document.createElement("select");
      ["رزرو شده","در حال استفاده","تکمیل شده","لغوشده","در انتظار انتقال"].forEach(v=>sel.add(new Option(v,v,v===b.status,v===b.status)));
      const save=document.createElement("button"); save.className="btn-primary btn-small"; save.textContent="ثبت وضعیت";
      save.onclick=async()=>{try{await api(`/api/admin/bookings/${b.id}/status`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({status:sel.value})});showNotice("وضعیت رزرو به‌روزرسانی شد.");loadAdmin();}catch(e){showNotice(e.message);}};
      div.append(title,sel,save); $("adminBookings").appendChild(div);
    });
    const roomTypes=["صورت‌جلسه تحویل اتاق","کمبود وسیله"];
    const repairTypes=["تعمیرات داخل اتاق","تعمیرات بخش عمومی"];
    const renderRequest=(r,target)=>{
      const div=document.createElement("div"); div.className="record";
      const title=document.createElement("div");
      title.innerHTML=`<b>درخواست ${r.id} - ${r.student}</b><br>${r.type}${r.location?` | ${r.location}`:""}<br>زمان ثبت: ${r.created_at?new Date(r.created_at).toLocaleString("fa-IR"):"نامشخص"}<br>${r.description}<br>وضعیت فعلی: ${r.status}`;
      div.appendChild(title);
      if(r.inventory?.length){const report=document.createElement("div");report.className="inventory-report";report.innerHTML="<b>گزارش وضعیت وسایل اتاق</b>";r.inventory.forEach(it=>{const line=document.createElement("p");line.textContent=`${it.name}: ${it.status}${it.note?" — توضیحات: "+it.note:""}`;report.appendChild(line);if(it.image_url){const a=document.createElement("a");a.href=it.image_url;a.target="_blank";a.textContent="مشاهده عکس خرابی";report.appendChild(a);}});div.appendChild(report);}
      const sel=document.createElement("select");
      ["ثبت شده","در حال بررسی","ارجاع به مسئول","در حال انجام","درخواست لغو","انجام شده","لغوشده"].forEach(v=>sel.add(new Option(v,v,v===r.status,v===r.status)));
      const save=document.createElement("button"); save.className="btn-primary btn-small"; save.textContent="ثبت وضعیت";
      save.onclick=async()=>{try{await api(`/api/admin/requests/${r.id}/status`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({status:sel.value})});showNotice("وضعیت درخواست به‌روزرسانی شد.");loadAdmin();}catch(e){showNotice(e.message);}};
      div.append(sel,save);
      const dt=document.createElement("input"); dt.type="datetime-local";
      const ap=document.createElement("button"); ap.className="btn-small btn-outline"; ap.textContent="ثبت زمان مراجعه";
      ap.onclick=async()=>{if(!dt.value)return showNotice("زمان مراجعه را انتخاب کنید.");try{await api(`/api/admin/requests/${r.id}/appointment`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({appointment_at:new Date(dt.value).toISOString()})});showNotice("زمان مراجعه ثبت شد.");loadAdmin();}catch(e){showNotice(e.message);}};
      div.append(dt,ap);
      if(r.image_url){const a=document.createElement("a");a.href=r.image_url;a.target="_blank";a.textContent="مشاهده تصویر";div.appendChild(a);}
      $(target).appendChild(div);
    };
    d.requests.forEach(r=>renderRequest(r,roomTypes.includes(r.type)?"adminRoomRequests":"adminRepairRequests"));
    const supportRows=await api("/api/admin/support/messages");
    supportRows.forEach(m=>{
      const row=document.createElement("div");row.className="record";
      const title=document.createElement("b");title.textContent=`${m.student} | شماره دانشجویی ${m.student_number} | اتاق ${m.room}`;
      const body=document.createElement("p");body.textContent=m.message;
      const time=document.createElement("small");time.textContent=new Date(m.created_at).toLocaleString("fa-IR");
      const reply=document.createElement("textarea");reply.rows=2;reply.placeholder="پاسخ مدیر به دانشجو...";reply.value=m.admin_reply||"";
      const send=document.createElement("button");send.className="btn-primary btn-small";send.textContent="ارسال پاسخ";
      send.onclick=async()=>{try{const result=await api(`/api/admin/support/messages/${m.id}/reply`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({reply:reply.value})});showNotice(result.message);await loadAdmin();}catch(e){showNotice(e.message);}};
      row.append(title,body,time);if(m.admin_reply){const previous=document.createElement("p");previous.className="support-reply-admin";previous.textContent=`پاسخ ثبت‌شده: ${m.admin_reply}`;row.appendChild(previous);}row.append(reply,send);$("adminSupportMessages").appendChild(row);
    });
    if(!d.bookings.length) $("adminBookings").textContent="رزروی وجود ندارد.";
    if(!d.requests.some(r=>roomTypes.includes(r.type))) $("adminRoomRequests").textContent="درخواست خدمات اتاقی ثبت نشده است.";
    if(!d.requests.some(r=>repairTypes.includes(r.type))) $("adminRepairRequests").textContent="درخواست تعمیری ثبت نشده است.";
    if(!supportRows.length) $("adminSupportMessages").textContent="پیام پشتیبانی ثبت نشده است.";
  } catch(err) { showNotice(err.message); }
}
resetMachineStatuses();
(async()=>{try{const user=await api("/api/me");showLoggedIn(user);}catch{} })();
