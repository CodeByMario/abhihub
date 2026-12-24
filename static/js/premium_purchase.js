(function () {
  const card = document.getElementById('premiumAccessCard');
  if (!card) return;

  const planList = document.getElementById('premiumPlanList');
  const loadingMessage = document.getElementById('premiumPlansLoading');
  const errorPanel = document.getElementById('premiumPlansError');
  const errorText = document.getElementById('premiumPlansErrorText');
  const retryButton = document.getElementById('premiumPlansRetry');
  const purchaseButton = document.getElementById('premiumPurchaseButton');
  const checkoutStatus = document.getElementById('premiumCheckoutStatus');
  const isPremium = card.dataset.premiumActive === 'true';
  const plansById = new Map();
  let razorpayScriptPromise = null;

  function setCheckoutStatus(message, state) {
    checkoutStatus.textContent = message;
    checkoutStatus.dataset.state = state || '';
  }

  function formatPrice(amount) {
    return '₹' + Number(amount).toLocaleString('en-IN');
  }

  function selectedPlan() {
    const selected = planList.querySelector('input[name="premiumPlan"]:checked');
    return selected ? plansById.get(selected.value) : null;
  }

  function updatePurchaseButton() {
    const plan = selectedPlan();
    purchaseButton.disabled = isPremium || !plan;
    purchaseButton.textContent = isPremium
      ? 'Premium already active'
      : (plan ? 'Continue · ' + formatPrice(plan.amount_inr) : 'Select a pass to continue');
  }

  function renderPlans(plans) {
    plansById.clear();
    planList.textContent = '';

    plans
      .filter(function (plan) {
        return plan && plan.id && plan.name && Number.isFinite(Number(plan.amount_inr)) && Number(plan.amount_inr) > 0;
      })
      .sort(function (a, b) {
        return Number(a.duration_seconds || 0) - Number(b.duration_seconds || 0);
      })
      .forEach(function (plan, index) {
        const planId = String(plan.id);
        plansById.set(planId, plan);

        const label = document.createElement('label');
        label.className = 'st-premium-plan';
        const radio = document.createElement('input');
        radio.type = 'radio';
        radio.name = 'premiumPlan';
        radio.value = planId;
        radio.id = 'premium-plan-' + index;
        radio.disabled = isPremium;

        const content = document.createElement('span');
        content.className = 'st-premium-plan-content';
        const heading = document.createElement('span');
        heading.className = 'st-premium-plan-head';
        const name = document.createElement('span');
        name.className = 'st-premium-plan-name';
        name.textContent = plan.name;
        const price = document.createElement('span');
        price.className = 'st-premium-plan-price';
        price.textContent = formatPrice(plan.amount_inr);
        heading.append(name, price);

        const description = document.createElement('span');
        description.className = 'st-premium-plan-description';
        description.textContent = plan.description || '';
        content.append(heading, description);
        label.append(radio, content);
        planList.appendChild(label);

        radio.addEventListener('change', function () {
          planList.querySelectorAll('.st-premium-plan').forEach(function (item) {
            item.classList.toggle('selected', item.querySelector('input').checked);
          });
          updatePurchaseButton();
          setCheckoutStatus('', '');
        });
      });

    if (!plansById.size) {
      throw new Error('No Premium passes are currently available.');
    }

    loadingMessage.hidden = true;
    errorPanel.hidden = true;
    planList.hidden = false;
    updatePurchaseButton();
  }

  async function loadPlans() {
    loadingMessage.hidden = false;
    errorPanel.hidden = true;
    planList.hidden = true;

    try {
      const response = await fetch('/api/payments/plans', {
        headers: { Accept: 'application/json' }
      });
      if (!response.ok) throw new Error('Could not load Premium plans. Please try again.');

      const data = await response.json();
      if (!data || !data.success || !Array.isArray(data.plans)) {
        throw new Error('Premium plans are temporarily unavailable.');
      }

      renderPlans(data.plans);
    } catch (error) {
      loadingMessage.hidden = true;
      errorText.textContent = error.message || 'Could not load Premium plans. Please try again.';
      errorPanel.hidden = false;
    }
  }

  function loadRazorpay() {
    if (typeof window.Razorpay === 'function') return Promise.resolve();
    if (razorpayScriptPromise) return razorpayScriptPromise;

    razorpayScriptPromise = new Promise(function (resolve, reject) {
      const script = document.createElement('script');
      script.src = 'https://checkout.razorpay.com/v1/checkout.js';
      script.async = true;
      script.onload = function () {
        if (typeof window.Razorpay === 'function') {
          resolve();
        } else {
          razorpayScriptPromise = null;
          reject(new Error('Razorpay Checkout could not be loaded. Please try again.'));
        }
      };
      script.onerror = function () {
        script.remove();
        razorpayScriptPromise = null;
        reject(new Error('Unable to reach Razorpay. Check your connection and try again.'));
      };
      document.head.appendChild(script);
    });

    return razorpayScriptPromise;
  }

  function restorePurchaseButton() {
    updatePurchaseButton();
  }

  async function startCheckout() {
    const plan = selectedPlan();
    if (!plan || isPremium || purchaseButton.disabled) return;

    purchaseButton.disabled = true;
    purchaseButton.textContent = 'Connecting to secure checkout…';
    setCheckoutStatus('Preparing your payment…');

    try {
      await loadRazorpay();
      const payload = plan.months
        ? { premium_tier: 'premium', premium_months: Number(plan.months) }
        : { plan_id: plan.id, purpose: 'Plan-' + plan.id };
      const response = await fetch('/api/payment/razorpay/initiate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (response.status === 401 || response.redirected) {
        window.location.assign('/login?next=' + encodeURIComponent(window.location.pathname + window.location.hash));
        return;
      }

      const order = await response.json();
      if (!response.ok || !order || !order.success || !order.order_id || !order.key_id) {
        throw new Error((order && (order.error || order.message)) || 'Could not start checkout. Please try again.');
      }

      const checkout = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency || 'INR',
        name: order.app_name || 'AbhiHub',
        description: plan.description || plan.name,
        order_id: order.order_id,
        prefill: order.prefill || {},
        theme: { color: '#2563eb' },
        handler: async function (payment) {
          setCheckoutStatus('Payment received. Confirming it securely…');
          try {
            const verifyResponse = await fetch('/api/payment/razorpay/verify', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(payment)
            });
            const verification = await verifyResponse.json();
            if (!verifyResponse.ok || !verification || !verification.success || !verification.redirect_url) {
              throw new Error((verification && (verification.error || verification.message)) || 'Payment confirmation is still pending.');
            }
            window.location.assign(verification.redirect_url);
          } catch (error) {
            const paymentId = payment.razorpay_payment_id || 'not provided';
            setCheckoutStatus(
              'Payment was submitted but could not be confirmed. Do not pay again yet. Contact support with payment ID ' + paymentId + '.',
              'error'
            );
          }
        },
        modal: {
          ondismiss: function () {
            restorePurchaseButton();
            setCheckoutStatus('Checkout closed. You can try again when ready.');
          }
        }
      });

      checkout.on('payment.failed', function (event) {
        restorePurchaseButton();
        const description = event && event.error && event.error.description;
        setCheckoutStatus(description || 'Payment failed. Please try again.', 'error');
      });
      checkout.open();
    } catch (error) {
      restorePurchaseButton();
      setCheckoutStatus(error.message || 'Unable to start checkout. Please try again.', 'error');
    }
  }

  purchaseButton.addEventListener('click', startCheckout);
  retryButton.addEventListener('click', loadPlans);
  loadPlans();
})();
