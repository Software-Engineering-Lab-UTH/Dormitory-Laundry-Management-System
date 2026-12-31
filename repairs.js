// منطق مستقل خدمات اتاق و تعمیرات خوابگاه
// وابستگی‌های عمومی مانند api، $، showNotice و showStudentPage در app.js تعریف شده‌اند.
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
