import base64

def prepare_minfo_exact():
    # EXACT JSON FORMAT REQUIRED (your formatting preserved 100%)
    json_str = """{
"browserScreenHeight":"1920",
"browserScreenWidth":"1080",
"browserTZ":"0",
"mobilePhone" :{ "cc":"994", "subscriber":"55777777777" }
}"""

    # For displaying in HTML: escape "
    escaped_json = json_str.replace('"', '&quot;')
    print(escaped_json)
    # Base64 encode the ORIGINAL (unescaped) JSON
    base64_encoded = base64.b64encode(json_str.encode()).decode()

    return {
        "pretty_json_html": escaped_json,
        "M_INFO": f'&quot;{base64_encoded}&quot;'
    }


result = prepare_minfo_exact()

if __name__ == "__main__":
    print("Pretty JSON with &quot;:")
    print(result["pretty_json_html"])
    print("\nM_INFO:")
    print(result["M_INFO"])
