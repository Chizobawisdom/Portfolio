# Create a client instance
from asyncua import Client, ua
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256
from asyncua.common.subscription import DataChangeEvent

async def main():
    client = Client(url="opc.tcp://localhost:4840/freeopcua/server/", auto_reconnect=True, reconnect_max_delay=5) # Create a client instance and set the URL of the server to connect to, with auto-reconnect enabled
    client.application_uri = "urn:opcua-demo:client"
    await client.set_security( 
        SecurityPolicyBasic256Sha256,
        certificate="client_cert.pem",
        private_key="client_key.pem",
        server_certificate="server_cert.pem",
        mode=ua.MessageSecurityMode.SignAndEncrypt
    ) 
    async with client as client: # Connect to the server
        objects = client.nodes.objects # Get the objects node of the server
        nsidx = await client.get_namespace_index("http://opcua-demo.wisdom") # Get the namespace index for the registered namespace
        myobj = await objects.get_child([f"{nsidx}:MyObject"]) # Get the "MyObject" node from the server

        temperature = await myobj.get_child([f"{nsidx}:Temperature"]) # Get the "Temperature" variable from "MyObject"
        counter = await myobj.get_child([f"{nsidx}:Counter"]) # Get the "Counter" variable from "MyObject"

        labels = {
            temperature.nodeid: "Temperature",
            counter.nodeid: "Counter",
        } # Create a dictionary to map node IDs to their corresponding labels for easier identification in the output

        async with await client.create_subscription(500) as subscription: # Create a subscription with a publishing interval of 500 milliseconds
            await subscription.subscribe_data_change(temperature)
            await subscription.subscribe_data_change(counter)

            async for event in subscription: # Listen for data change events from the subscribed variables
                if isinstance(event, DataChangeEvent):
                    label = labels.get(event.node.nodeid, str(event.node.nodeid))
                    data_value = event.data.monitored_item.Value

                    if data_value.SourceTimestamp is not None: # Check if the source timestamp is available
                        timestamp = data_value.SourceTimestamp.isoformat(timespec="milliseconds")
                        time_text = f"{timestamp} (source)"
                    elif data_value.ServerTimestamp is not None: # Check if the server timestamp is available
                        timestamp = data_value.ServerTimestamp.isoformat(timespec="milliseconds")
                        time_text = f"{timestamp} (server)"
                    else:
                        time_text = "timestamp unavailable"

                    status = data_value.StatusCode # Get the status code of the data value
                    quality = status.name if status is not None else "Good" # Get the quality of the data value based on the status code

                    print(f"{time_text} | {label}: {event.value} | quality={quality}") # Print the timestamp, label, value, and quality of the data change event to the console

if __name__ == "__main__":
    import asyncio
    asyncio.run(main()) # Run the main function