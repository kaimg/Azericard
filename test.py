import api
from config import payment_config
from datetime import datetime

def time_test():
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    print(timestamp)

def test():
    #print(api.start_payment())
    #payment_config.print_terminal() 
    #payment_config.print_m_info()
    payment_config.print_payment_config()
    #print(f"Status check: {api.status_check()}")

if __name__ == "__main__":
    # we need to write to html file the response from the API
    html_file = api.authenticate()
    print(html_file)
    with open("response.html", "w") as f:
        f.write(html_file)
    #print(api.authenticate())
    test()
    #time_test()