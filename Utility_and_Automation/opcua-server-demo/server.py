# Create a server instance
import asyncio
import random
from asyncua import ua
from asyncua import Server
from datetime import datetime, timezone

async def publish_readings(readings, status_code):
    timestamp = datetime.now(timezone.utc)

    for node, value in readings:
        await node.write_value(
            ua.DataValue(
                Value=ua.Variant(value),
                StatusCode=ua.StatusCode(status_code),
                SourceTimestamp=timestamp,
            )
        )

async def main():
    server = Server()
    await server.init()
    server.set_endpoint("opc.tcp://localhost:4840/freeopcua/server/") # Set the endpoint for the server to listen on
    await server.set_application_uri("urn:opcua-demo:server") # Set the application URI for the server

    server.set_security_policy([
        ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt
    ]) # Set the security policy for the server to use Basic256Sha256 with SignAndEncrypt mode

    await server.load_certificate("server_cert.pem")
    await server.load_private_key("server_key.pem")
    idx = await server.register_namespace("http://opcua-demo.wisdom") # Register a new namespace for the server

    myobj = await server.nodes.objects.add_object(idx, "MyObject") # Add a new object to the server
    temperature = await myobj.add_variable(idx, "Temperature", 21.5) # 1st variable
    counter = await myobj.add_variable(idx, "Counter", 0) # 2nd variable
    await temperature.set_writable() # Set the variables to be writable
    await counter.set_writable() # Set the variables to be writable
    async with server: # Start the server and keep it running until interrupted
        print("Server started at {}".format(server.endpoint))
        temp_value = await temperature.read_value() #  Initialize the temperature value by reading the current value from the server
        counter_value = await counter.read_value() # Initialize the counter value by reading the current value from the server

        while True:
            print("Simulated device running")

            for _ in range(8):
                temp_value = max(
                    18.0, min(25.0, temp_value + random.uniform(-0.2, 0.2))
                )
                counter_value += 1
                readings = ((temperature, temp_value), (counter, counter_value))

                await publish_readings(readings, ua.StatusCodes.Good)
                await asyncio.sleep(1)

            print("Simulated device paused for 5 seconds")
            await publish_readings(
                readings, ua.StatusCodes.UncertainNoCommunicationLastUsableValue
            ) 
            await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(main())
    