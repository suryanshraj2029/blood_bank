// Blood Bank & Donor Availability Portal - Client-Side ES6 Validation & Interactions

document.addEventListener("DOMContentLoaded", () => {
  // 1. Role toggle on /register (show/require Donor medical fields only when role === "Donor")
  const roleSelect = document.getElementById("regRoleSelect");
  const donorFieldsWrapper = document.getElementById("donorMedicalFields");
  if (roleSelect && donorFieldsWrapper) {
    const donorInputs = donorFieldsWrapper.querySelectorAll("input, select");

    const syncDonorFields = () => {
      const isDonor = roleSelect.value === "Donor";
      donorFieldsWrapper.style.display = isDonor ? "block" : "none";
      donorInputs.forEach((el) => {
        el.disabled = !isDonor;
        el.required = isDonor;
      });
    };

    syncDonorFields();
    roleSelect.addEventListener("change", syncDonorFields);
  }

  // 2. Client-side validation for registration & donor profile forms
  const validatedForms = document.querySelectorAll(".needs-clinical-validation");
  validatedForms.forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!form.checkValidity()) {
        event.preventDefault();
        event.stopPropagation();
      }
      form.classList.add("was-validated");
    });
  });

  // 3. Live AJAX toggle for Donor Real-Time Availability switch
  const availToggle = document.getElementById("donorAvailabilityToggle");
  if (availToggle) {
    const statusText = document.getElementById("availabilityStatusText");
    const box = document.getElementById("availabilityBox");
    const endpoint = availToggle.dataset.endpoint;

    availToggle.addEventListener("change", async () => {
      const desired = availToggle.checked;
      availToggle.disabled = true;

      try {
        const resp = await fetch(endpoint, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
          },
          body: JSON.stringify({ is_available: desired }),
        });
        const data = await resp.json();
        if (!resp.ok || !data.ok) {
          throw new Error(data.error || "Failed to update availability");
        }
        const active = Boolean(data.is_available);
        availToggle.checked = active;
        if (statusText) {
          statusText.textContent = active ? "Status: AVAILABLE" : "Status: UNAVAILABLE";
          statusText.classList.toggle("text-success", active);
          statusText.classList.toggle("text-danger", !active);
        }
        if (box) {
          box.classList.toggle("is-unavailable", !active);
        }
      } catch (err) {
        availToggle.checked = !desired;
        alert(`Could not update availability: ${err.message}`);
      } finally {
        availToggle.disabled = false;
      }
    });
  }

  // 4. Populate Hospital Request Modal on /hospital/search
  const requestModal = document.getElementById("requestBloodModal");
  if (requestModal) {
    requestModal.addEventListener("show.bs.modal", (event) => {
      const triggerBtn = event.relatedTarget;
      if (!triggerBtn) return;

      const bankId = triggerBtn.getAttribute("data-bank-id") || "";
      const bankName = triggerBtn.getAttribute("data-bank-name") || "";
      const bg = triggerBtn.getAttribute("data-blood-group") || "";
      const maxUnits = triggerBtn.getAttribute("data-units") || "1";

      document.getElementById("modalBankId").value = bankId;
      document.getElementById("modalBankName").textContent = bankName;
      document.getElementById("modalBloodGroupInput").value = bg;
      document.getElementById("modalBloodGroupBadge").textContent = bg;
      document.getElementById("modalAvailableHint").textContent = `Available at bank: ${maxUnits} units`;
    });
  }

  // 5. Populate Edit Blood Bank Modal on /admin/inventory
  const editBankModal = document.getElementById("editBankModal");
  if (editBankModal) {
    editBankModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      const form = document.getElementById("editBankForm");
      form.action = btn.getAttribute("data-action");
      document.getElementById("editBankName").value = btn.getAttribute("data-name") || "";
      document.getElementById("editLicenseNo").value = btn.getAttribute("data-license") || "";
      document.getElementById("editAddress").value = btn.getAttribute("data-address") || "";
      document.getElementById("editCity").value = btn.getAttribute("data-city") || "";
      document.getElementById("editContactNo").value = btn.getAttribute("data-contact") || "";
      document.getElementById("editEmail").value = btn.getAttribute("data-email") || "";
    });
  }

  // 6. Populate Update Stock Modal on /admin/inventory
  const updateStockModal = document.getElementById("updateStockModal");
  if (updateStockModal) {
    updateStockModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      document.getElementById("stockInventoryId").value = btn.getAttribute("data-inv-id") || "";
      document.getElementById("stockBankId").value = btn.getAttribute("data-bank-id") || "";
      document.getElementById("stockBloodGroupLabel").textContent = btn.getAttribute("data-bg") || "";
      document.getElementById("stockUnitsInput").value = btn.getAttribute("data-units") || "0";
    });
  }
});
