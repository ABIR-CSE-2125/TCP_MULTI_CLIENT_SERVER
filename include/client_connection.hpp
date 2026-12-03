
#ifndef CLIENT_CONNECTION_HPP
#define CLIENT_CONNECTION_HPP

#include "unique_socket.hpp"
#include <string>

using ConnectionID = std::string;

struct ClientConnection
{
    ConnectionID id;
    UniqueSocket socket;
};

ConnectionID generate_connection_id();

#endif
