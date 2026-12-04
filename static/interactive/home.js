// for sms communications
function ChatOnSMS() {
  const title = "Hello Sir, I need help with my project, please.";
  const phoneNumber = "233209921290"; 
  const smsUrl = `sms:${phoneNumber}?body=${decodeURIComponent(
    title
  )}`;
  window.location.href = smsUrl;
}


// for whatsapp communications
function ChatOnWhatsApp() {
    const confirmChat = confirm(
      "You are about to chat CollegeBox Admin\nIf Whatsapp does not open automatically, manually chat on 0274216832"
    );
    if (!confirmChat) return;

    const phone = "233274216832";
    const message = encodeURIComponent("Hello Sir, I need help with my project, please.");
    const isMobile = /iPhone|iPad|iPod|Android/i.test(navigator.userAgent);

    if (isMobile) {
      window.location.href = `https://wa.me/${phone}?text=${message}`;
    } else {
      const desktopUrl = `whatsapp://send?phone=${phone}&text=${message}`;
      const webUrl = `https://web.whatsapp.com/send?phone=${phone}&text=${message}`;
      const iframe = document.createElement('iframe');
      iframe.style.display = 'none';
      iframe.src = desktopUrl;
      
      document.body.appendChild(iframe);
      setTimeout(() => {
        window.open(webUrl, '_blank');
        document.body.removeChild(iframe);
      }, 2000); 
    }
  }



// Floating Share Button functionality

function getShareContent() {
    const title = "Hello friend, I just discovered a platform called CollegeBox which is full of educational resources.\nYou can get lesson plans, vetted action research topics and samples for free.\nFor more info, contact admin at 0274216832 or visit:";

    // Dynamically get the current page URL
    const url = window.location.href;

    return { title, url };
}

// Function to share via SMS
function shareOnSMS() {
    const { title, url } = getShareContent();

    const message = `${title}\n${url}`;

    window.location.href = `sms:?body=${encodeURIComponent(message)}`;
}

// Function to share on Facebook
function shareOnFacebook() {
    const { title, url } = getShareContent();

    const shareUrl = `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(url)}&quote=${encodeURIComponent(title)}`;

    window.open(shareUrl, '_blank');
}

// Function to share on Twitter / X
function shareOnTwitter() {
    const { title, url } = getShareContent();

    const shareUrl = `https://twitter.com/intent/tweet?url=${encodeURIComponent(url)}&text=${encodeURIComponent(title)}`;

    window.open(shareUrl, '_blank');
}

// Function to share on WhatsApp
function shareOnWhatsApp() {
    const { title, url } = getShareContent();

    const message = `${title}\n\n${url}`;

    const shareUrl = `https://api.whatsapp.com/send?text=${encodeURIComponent(message)}`;

    window.open(shareUrl, '_blank');
}

// Function to copy link to clipboard
function copyLink() {
    const { title, url } = getShareContent();

    const textToCopy = `${title}\n\n${url}`;

    navigator.clipboard.writeText(textToCopy).then(() => {
        const copyBtn = document.getElementById('copyLinkBtnFloat');

        if (!copyBtn) return;

        const originalText = copyBtn.innerHTML;

        copyBtn.innerHTML = '<i class="bi bi-check"></i> Copied!';

        setTimeout(() => {
            copyBtn.innerHTML = originalText;
        }, 2000);

    }).catch(err => {
        console.error('Failed to copy:', err);
        alert('Failed to copy link');
    });
}

// Function to toggle share options
function toggleShareOptions() {
    const shareOptions = document.getElementById('shareOptionsFloat');

    if (shareOptions) {
        shareOptions.classList.toggle('show');
    }
}
