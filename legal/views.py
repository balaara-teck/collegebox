
from django.shortcuts import render
from django.http import Http404


POLICIES = {
    "terms": {
        "title": "Terms and Conditions",
        "description": "The rules governing your use of CollegeBox.",
        "sections": [
            {
                "heading": "1. About CollegeBox",
                "body": [
                    "CollegeBox is an educational resource platform providing access to educational materials, research resources and related learning services.",
                    "CollegeBox is currently operated by an individual. Its full legal operator details and contact address must be published here before this document is treated as final."
                ]
            },
            {
                "heading": "2. Eligibility and accounts",
                "body": [
                    "Users must provide accurate information when creating an account and must keep their login credentials secure.",
                    "Users under 18 must not create or use accounts independently until CollegeBox has implemented and published an appropriate child-safeguarding and guardian-consent process."
                ]
            },
            {
                "heading": "3. Acceptable use",
                "body": [
                    "Users must not misuse the platform, attempt unauthorised access, distribute harmful content, interfere with platform security or violate another person's rights.",
                    "Users must not reproduce, resell, redistribute or publicly share paid resources except where the relevant licence or permission allows it."
                ]
            },
            {
                "heading": "4. Educational resources",
                "body": [
                    "Resources may be created by CollegeBox or contributed by other authors.",
                    "Access to a resource does not automatically transfer ownership or copyright to the user. The applicable licence or purchase terms determine permitted use."
                ]
            },
            {
                "heading": "5. Payments and purchases",
                "body": [
                    "Prices, applicable fees, payment methods and access conditions must be displayed before a user completes a purchase.",
                    "Payments may be processed through third-party payment providers. CollegeBox does not request or store users' Mobile Money PINs."
                ]
            },
            {
                "heading": "6. Refunds",
                "body": [
                    "Refund requests are handled under the CollegeBox Refund Policy and applicable Ghanaian consumer-protection law.",
                    "Nothing in these terms removes a consumer right that cannot lawfully be excluded."
                ]
            },
            {
                "heading": "7. Suspension and termination",
                "body": [
                    "CollegeBox may restrict or suspend an account where there is a reasonable concern about fraud, security, unlawful activity or serious violation of these terms, subject to applicable law."
                ]
            },
            {
                "heading": "8. Changes to these terms",
                "body": [
                    "CollegeBox may update these terms when its services or legal obligations change. Material changes will be communicated through the platform or another appropriate contact method."
                ]
            }
        ]
    },

    "privacy": {
        "title": "Privacy Policy",
        "description": "How CollegeBox collects, uses and protects personal information.",
        "sections": [
            {
                "heading": "1. Information we collect",
                "body": [
                    "CollegeBox may collect names, email addresses, profile pictures and payment or transaction records.",
                    "Payment providers may separately collect payment information required to process Mobile Money or bank payments. CollegeBox should not collect Mobile Money PINs or banking passwords."
                ]
            },
            {
                "heading": "2. Why we collect information",
                "body": [
                    "We use account information to create and manage accounts, authenticate users, provide educational resources, communicate about accounts and provide customer support.",
                    "Transaction information is used to confirm purchases, provide access to resources, maintain transaction records, prevent fraud and resolve payment disputes."
                ]
            },
            {
                "heading": "3. Sharing information",
                "body": [
                    "Information may be shared with service providers where necessary to operate the platform, including hosting providers, email services and payment gateways.",
                    "Information may also be disclosed where required by law. CollegeBox should identify its actual service providers and relevant data-sharing arrangements before publication."
                ]
            },
            {
                "heading": "4. Data security",
                "body": [
                    "CollegeBox will implement reasonable technical and organisational measures to protect personal information against unauthorised access, loss, misuse or disclosure.",
                    "No online service can guarantee absolute security."
                ]
            },
            {
                "heading": "5. Data retention",
                "body": [
                    "Personal information will be retained only for as long as reasonably necessary for the purposes for which it was collected, subject to applicable legal, accounting and dispute-resolution requirements.",
                    "CollegeBox must establish and publish actual retention periods for account, profile and transaction information."
                ]
            },
            {
                "heading": "6. Your rights",
                "body": [
                    "Subject to applicable law, individuals may request information about their personal data, seek correction of inaccurate information, object to certain processing and exercise applicable rights relating to consent.",
                    "Requests should be sent to the CollegeBox privacy contact published on this page."
                ]
            },
            {
                "heading": "7. Children's information",
                "body": [
                    "CollegeBox is developing safeguards for users under 18. Until an appropriate process is established, independent registration by children is not permitted.",
                    "A parent or legal guardian who believes a child's personal information has been submitted should contact CollegeBox using the privacy contact details below."
                ]
            },
            {
                "heading": "8. Contact",
                "body": [
                    "Privacy contact: 0209921290 | azontostick90@gmail.com .",
                    "Responsible operator: Solomon Ankyelle Balaara | Five Five House | Kaleo | XO-4059-4414"
                ]
            }
        ]
    },

    "cookies": {
        "title": "Cookie Policy",
        "description": "How CollegeBox uses cookies and similar technologies.",
        "sections": [
            {
                "heading": "1. What are cookies?",
                "body": [
                    "Cookies are small files stored by a browser to support website functionality, remember sessions and perform other permitted purposes."
                ]
            },
            {
                "heading": "2. Essential cookies",
                "body": [
                    "CollegeBox uses Django session and security-related cookies where required for account authentication, session management and request protection."
                ]
            },
            {
                "heading": "3. Local storage",
                "body": [
                    "CollegeBox may use browser local storage to remember display preferences, such as the user's light or dark theme. Local storage is not a cookie."
                ]
            },
            {
                "heading": "4. Analytics and third-party technologies",
                "body": [
                    "Any analytics, advertising or third-party tracking technologies will be identified here after CollegeBox completes an audit of its website, scripts and service providers."
                ]
            },
            {
                "heading": "5. Managing cookies",
                "body": [
                    "Users can manage or delete cookies through their browser settings. Disabling essential cookies may prevent login or other website functions from working correctly."
                ]
            }
        ]
    },

    "copyright": {
        "title": "Copyright Policy",
        "description": "Ownership, permitted use and protection of educational materials.",
        "sections": [
            {
                "heading": "1. CollegeBox materials",
                "body": [
                    "Original materials created by CollegeBox remain the property of their respective copyright owners, subject to applicable law and any licence granted to users."
                ]
            },
            {
                "heading": "2. Contributor materials",
                "body": [
                    "Contributors retain the rights they own unless a separate written agreement states otherwise.",
                    "Contributors must have the necessary rights or permissions to submit materials and must agree to the licence CollegeBox requires to host, display, distribute or sell those materials."
                ]
            },
            {
                "heading": "3. User permissions",
                "body": [
                    "Purchasing or downloading a resource does not automatically transfer copyright ownership.",
                    "Users may use resources only within the permissions stated on the resource page, purchase terms or applicable licence."
                ]
            },
            {
                "heading": "4. Copyright complaints",
                "body": [
                    "A person who believes that material on CollegeBox infringes their copyright should contact [INSERT COPYRIGHT CONTACT EMAIL], identify the material and explain the rights they believe have been infringed.",
                    "CollegeBox will review properly submitted complaints and take appropriate action."
                ]
            }
        ]
    },

    "refunds": {
        "title": "Refund and Cancellation Policy",
        "description": "How CollegeBox handles payments, cancellations and refund requests.",
        "sections": [
            {
                "heading": "1. Payment confirmation",
                "body": [
                    "A purchase is considered confirmed only after the payment provider or CollegeBox's verified transaction records indicate successful payment."
                ]
            },
            {
                "heading": "2. Duplicate and failed payments",
                "body": [
                    "Users should contact CollegeBox if they are charged more than once or if a payment is deducted without the purchased resource becoming available.",
                    "CollegeBox will investigate the transaction with the payment provider and arrange an appropriate correction or refund where justified."
                ]
            },
            {
                "heading": "3. Inaccessible or incorrect resources",
                "body": [
                    "If a purchased resource is unavailable, corrupted or materially different from its description, users should contact CollegeBox with their transaction reference."
                ]
            },
            {
                "heading": "4. Cancellation and statutory rights",
                "body": [
                    "Refund and cancellation requests will be considered under applicable Ghanaian law, including any statutory cancellation rights that apply to the transaction.",
                    "This policy does not remove rights that consumers have under applicable law."
                ]
            },
            {
                "heading": "5. How to request a refund",
                "body": [
                    "Send your request to [INSERT SUPPORT EMAIL] with your account email, transaction reference, purchase date and a description of the problem.",
                    "Do not send your Mobile Money PIN, password or full banking credentials."
                ]
            }
        ]
    },

    "disclaimer": {
        "title": "Educational Disclaimer",
        "description": "Important information about the use of CollegeBox educational resources.",
        "sections": [
            {
                "heading": "1. Educational purpose",
                "body": [
                    "CollegeBox provides educational resources intended to support learning, teaching, research and professional development."
                ]
            },
            {
                "heading": "2. Accuracy and suitability",
                "body": [
                    "Educational requirements and institutional expectations may differ. Users should review, verify and adapt resources to their particular academic or professional context."
                ]
            },
            {
                "heading": "3. Academic integrity",
                "body": [
                    "Users are responsible for complying with their institution's academic integrity rules.",
                    "Resources must not be submitted as original work where doing so would breach academic rules or misrepresent authorship."
                ]
            },
            {
                "heading": "4. No guaranteed outcomes",
                "body": [
                    "CollegeBox does not guarantee examination results, grades, academic approval, professional certification or any particular outcome from using its resources."
                ]
            }
        ]
    }
}


def policy_page(request, slug):
    policy = POLICIES.get(slug)

    if policy is None:
        raise Http404("Policy not found")

    return render(
        request,
        "legal/policy_page.html",
        {"policy": policy}
    )

