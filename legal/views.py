from django.http import Http404
from django.shortcuts import render


LAST_UPDATED = "December 8, 2026"

POLICIES = {
    "terms": {
        "title": "Terms of Service",
        "description": "Terms for using CollegeBox and its educational services.",
        "sections": [
            {
                "heading": "1. About CollegeBox",
                "body": [
                    "CollegeBox provides educational resources, teaching materials, research resources, and online quizzes.",
                    "CollegeBox is operated by Solomon Ankyelle Balaara at Five Five House, Kaleo, XO-4059-4414, Ghana. References to “CollegeBox,” “we,” or “us” mean the operator.",
                ],
            },
            {
                "heading": "2. Acceptance and eligibility",
                "body": [
                    "By creating an account or using CollegeBox, you agree to these terms and the policies linked from the Legal page. If you do not agree, do not use the service.",
                    "If you are under 18, you may use CollegeBox only with the permission and supervision of a parent or legal guardian. The parent or guardian is responsible for reviewing these terms with you and for your use of the service.",
                    "You must provide accurate account information, keep your sign-in details secure, and tell us promptly if you suspect unauthorised use of your account.",
                ],
            },
            {
                "heading": "3. Acceptable use",
                "body": [
                    "Use CollegeBox lawfully and do not attempt to gain unauthorised access, interfere with its operation or security, upload harmful material, mislead other users, or violate another person's rights.",
                    "Do not copy, resell, publish, or redistribute paid resources unless the resource's licence or applicable law permits it.",
                ],
            },
            {
                "heading": "4. Educational resources and intellectual property",
                "body": [
                    "Resources may be created by CollegeBox or supplied by their respective authors. A purchase or download gives you only the permissions stated on the resource page or in an applicable licence; it does not transfer copyright ownership.",
                    "If you provide material for publication on CollegeBox, you confirm that you have the rights needed to provide it. You retain any rights you own and grant CollegeBox permission to host, display, and distribute the material as needed to provide the service and as otherwise agreed with you.",
                ],
            },
            {
                "heading": "5. Purchases and payments",
                "body": [
                    "Prices are shown before checkout and are charged in Ghana cedis (GHS) unless stated otherwise. A purchase is complete after the payment is verified and the resource is made available.",
                    "Payments are processed by Paystack. CollegeBox does not ask for or store your Mobile Money PIN, card PIN, or online-banking password. Payment information is handled by the payment provider under its own terms and privacy practices.",
                ],
            },
            {
                "heading": "6. Refunds",
                "body": [
                    "Refund and cancellation requests are handled under the CollegeBox Refund Policy. Nothing in that policy or these terms limits a consumer right that cannot legally be excluded.",
                ],
            },
            {
                "heading": "7. Availability and suspension",
                "body": [
                    "We aim to keep CollegeBox available and accurate, but access may be interrupted for maintenance, security, or circumstances outside our reasonable control. We may restrict or suspend access where reasonably necessary to protect users, the service, or to address unlawful or seriously harmful use.",
                ],
            },
            {
                "heading": "8. Liability",
                "body": [
                    "To the extent permitted by law, CollegeBox is not responsible for indirect loss arising from use of the service or for decisions made using educational materials. This does not exclude liability or consumer rights that applicable law does not allow us to exclude.",
                ],
            },
            {
                "heading": "9. Governing law and international use",
                "body": [
                    "These terms are governed by the laws of Ghana. If you access CollegeBox from another country, you are responsible for complying with local laws that apply to your use. Nothing in these terms removes mandatory rights or protections that apply where you live.",
                ],
            },
            {
                "heading": "10. Changes and contact",
                "body": [
                    "We may update these terms when the service or applicable requirements change. We will publish the revised terms here and update the date shown above. Continued use after an update means you accept the revised terms, to the extent permitted by law.",
                    "For questions about these terms, contact balaarasolomon9@gmail.com or call 0209921290.",
                ],
            },
        ],
    },
    "privacy": {
        "title": "Privacy Policy",
        "description": "How CollegeBox handles personal information in Ghana and for users elsewhere.",
        "sections": [
            {
                "heading": "1. Who is responsible",
                "body": [
                    "CollegeBox is operated by Solomon Ankyelle Balaara at Five Five House, Kaleo, XO-4059-4414, Ghana. This policy is intended to explain our handling of personal information under Ghana's Data Protection Act, 2012 (Act 843), where applicable, and other mandatory privacy laws that apply to users in other countries.",
                ],
            },
            {
                "heading": "2. Information CollegeBox handles",
                "body": [
                    "Account information includes your email address and, when provided or needed for a purchase, your name. A Q-Quix profile may also include an optional profile picture.",
                    "When you use Q-Quix, CollegeBox records quiz attempts and related answers, scores, accuracy, and timestamps so the service can run quizzes and show results and history.",
                    "For purchases, CollegeBox records the resource purchased, amount, payment reference, payment status, and relevant dates. Paystack receives information needed to initiate and verify payment, including your email, amount, currency, transaction reference, and transaction metadata identifying the relevant CollegeBox account and item.",
                    "If you contact us, we handle the information you include in your message. Paid PDF resources may be personalized with the purchaser's name and email address.",
                ],
            },
            {
                "heading": "3. How information is used",
                "body": [
                    "We use information to create and secure accounts, provide learning resources and quiz features, process and verify purchases, deliver purchased files, respond to support requests, prevent misuse, and meet legal or accounting obligations.",
                ],
            },
            {
                "heading": "4. Service providers and disclosures",
                "body": [
                    "Paystack processes payment transactions. CollegeBox uses Gmail SMTP to send service emails, including purchased documents. The initial hosting provider is planned to be PythonAnywhere. CollegeBox may move to Google-hosted infrastructure as usage grows; Google is not identified as a current hosting provider, and this policy will be updated if that change occurs.",
                    "These providers may process information on systems outside Ghana. Where applicable, CollegeBox will take steps required by Ghanaian law and other mandatory laws governing international transfers. Providers may also handle information under their own privacy terms.",
                    "We do not sell personal information. We may disclose information where required by law or where reasonably necessary to protect users, the service, or our legal rights.",
                ],
            },
            {
                "heading": "5. Cookies and local storage",
                "body": [
                    "CollegeBox uses essential session and security cookies for functions such as sign-in and request protection. The site also uses browser local storage for preferences such as theme and navigation display; local storage is not a cookie.",
                    "At the date of this policy, the CollegeBox codebase does not include analytics or advertising tracking scripts. Third-party services, including a payment provider's checkout, may use their own technologies under their own policies.",
                ],
            },
            {
                "heading": "6. Retention and security",
                "body": [
                    "We keep personal information for as long as reasonably needed to provide the service, maintain security, resolve disputes, and meet legal or accounting requirements. Different records may need to be kept for different periods; CollegeBox does not currently publish fixed retention periods.",
                    "We use reasonable measures intended to protect information from unauthorised access, loss, or misuse. No internet service can guarantee absolute security.",
                ],
            },
            {
                "heading": "7. Children and guardians",
                "body": [
                    "Users under 18 may use CollegeBox only with permission and supervision from a parent or legal guardian. A parent or guardian who has a concern about a child's information may contact us using the details below.",
                ],
            },
            {
                "heading": "8. Your choices and privacy requests",
                "body": [
                    "Subject to applicable law, you may ask us to provide access to personal information we hold about you, correct inaccurate information, or consider a request to restrict or delete information. We may need to verify your identity and may retain information where required by law or needed for legitimate service, security, or accounting purposes.",
                    "To make a privacy request or raise a concern, email balaarasolomon9@gmail.com or call 0209921290. You may also have the right to contact the relevant data-protection authority in your country.",
                ],
            },
        ],
    },
    "cookies": {
        "title": "Cookie and Local Storage Policy",
        "description": "The browser storage technologies used by CollegeBox.",
        "sections": [
            {
                "heading": "1. Cookies",
                "body": [
                    "Cookies are small data files stored by your browser. CollegeBox uses essential Django session and security cookies to support sign-in, session management, and request protection.",
                ],
            },
            {
                "heading": "2. Local storage",
                "body": [
                    "CollegeBox uses browser local storage to remember display preferences such as the selected theme and navigation layout. Local storage is stored by your browser but is separate from cookies.",
                ],
            },
            {
                "heading": "3. Analytics and third-party services",
                "body": [
                    "As of December 8, 2026, the CollegeBox codebase does not include analytics or advertising tracking scripts. Paystack or other third-party services may use cookies or similar technologies on their own pages and are governed by their own policies.",
                    "If CollegeBox adds analytics, advertising, or other non-essential tracking, this policy will be updated and any consent required by applicable law will be requested.",
                ],
            },
            {
                "heading": "4. Managing browser storage",
                "body": [
                    "You can delete or block cookies and clear local storage through your browser settings. Blocking essential cookies may prevent sign-in or other features from working correctly.",
                ],
            },
            {
                "heading": "5. Contact",
                "body": [
                    "For questions about cookies or privacy, email balaarasolomon9@gmail.com or call 0209921290.",
                ],
            },
        ],
    },
    "copyright": {
        "title": "Copyright and Intellectual Property Policy",
        "description": "How educational materials on CollegeBox may be used and how to report copyright concerns.",
        "sections": [
            {
                "heading": "1. Ownership",
                "body": [
                    "Copyright and other intellectual-property rights belong to CollegeBox or to the relevant authors and rights holders. A resource's availability on CollegeBox does not make it public domain.",
                ],
            },
            {
                "heading": "2. Contributor materials",
                "body": [
                    "A person who provides material for publication must have the rights or permissions needed to do so. Contributors retain rights they own, subject to any separate written agreement and the permission needed by CollegeBox to host and provide the material.",
                ],
            },
            {
                "heading": "3. User permissions",
                "body": [
                    "Unless a resource licence or applicable law says otherwise, users may use a resource for personal educational purposes but may not resell, republish, or distribute it to others. Purchasing or downloading a resource does not transfer its copyright.",
                ],
            },
            {
                "heading": "4. Reporting a concern",
                "body": [
                    "If you believe material on CollegeBox infringes your copyright, email balaarasolomon9@gmail.com. Include your contact details, identify the work and the material in question, explain your rights and concern, and provide any supporting information.",
                    "We will review a sufficiently detailed notice, may ask for further information, and may restrict or remove material where appropriate or required by law. Knowingly false claims may have legal consequences.",
                ],
            },
        ],
    },
    "refunds": {
        "title": "Refund and Cancellation Policy",
        "description": "How CollegeBox handles digital-resource purchases and refund requests.",
        "sections": [
            {
                "heading": "1. Payment confirmation",
                "body": [
                    "A purchase is confirmed after CollegeBox verifies successful payment through Paystack. Keep your transaction reference in case you need help.",
                ],
            },
            {
                "heading": "2. Duplicate, failed, or uncompleted payments",
                "body": [
                    "Contact us if you were charged more than once, a payment failed but money was deducted, or a successful payment did not provide access to the purchased resource. We will check the transaction with Paystack and arrange a correction or refund where appropriate.",
                ],
            },
            {
                "heading": "3. Inaccessible or materially incorrect resources",
                "body": [
                    "If a purchased resource is unavailable, corrupted, or materially different from its description, contact us with your account email, transaction reference, and a description of the problem. We will investigate and, where appropriate, provide access, correct or replace the resource, or issue a refund.",
                ],
            },
            {
                "heading": "4. Change of mind and statutory rights",
                "body": [
                    "Once a digital resource has been successfully delivered or made available, we do not offer a refund solely because a customer changes their mind. This rule does not apply where a refund or cancellation right is required by applicable law.",
                    "This policy is intended to operate under Ghanaian law and does not limit mandatory consumer rights in Ghana or in another country where you live.",
                ],
            },
            {
                "heading": "5. How to request help",
                "body": [
                    "Email balaarasolomon9@gmail.com or call 0209921290. Include your account email, transaction reference, purchase date, and a short explanation. Never send your password, Mobile Money PIN, card PIN, or full banking credentials.",
                ],
            },
        ],
    },
    "disclaimer": {
        "title": "Educational Disclaimer",
        "description": "Important information about CollegeBox learning and teaching resources.",
        "sections": [
            {
                "heading": "1. Educational purpose",
                "body": [
                    "CollegeBox provides materials and quizzes to support learning, teaching, research, and professional development. The resources are general educational information, not a substitute for advice from a qualified professional.",
                ],
            },
            {
                "heading": "2. Accuracy and suitability",
                "body": [
                    "Curricula, institutional requirements, and professional standards may change or differ. Review and verify materials, and adapt them to your context before relying on them.",
                ],
            },
            {
                "heading": "3. Academic integrity",
                "body": [
                    "You are responsible for following your institution's rules. Do not present another person's work or a CollegeBox resource as your own where that would breach those rules or misrepresent authorship.",
                ],
            },
            {
                "heading": "4. No guaranteed results",
                "body": [
                    "CollegeBox does not guarantee examination results, grades, academic approval, certification, or any particular outcome from using its materials or quizzes.",
                ],
            },
            {
                "heading": "5. Contact",
                "body": [
                    "For questions about this disclaimer or a resource, email balaarasolomon9@gmail.com or call 0209921290.",
                ],
            },
        ],
    },
}


def policy_index(request):
    policies = [
        (slug, policy)
        for slug, policy in POLICIES.items()
    ]
    return render(request, "legal/policy_index.html", {"policies": policies})


def policy_page(request, slug):
    policy = POLICIES.get(slug)
    if policy is None:
        raise Http404("Policy not found")

    return render(
        request,
        "legal/policy_page.html",
        {"policy": policy, "last_updated": LAST_UPDATED},
    )
