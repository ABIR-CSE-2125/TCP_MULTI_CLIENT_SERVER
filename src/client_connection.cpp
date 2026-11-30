#include "client_connection.hpp"
#include <random>
#include <string>

ConnectionID generate_connection_id()
{
    static std::random_device rd;
    static std::mt19937 generator(rd());

    static std::uniform_int_distribution<int> distribution(1000, 9999);

    return "CLIENT_" + std::to_string(distribution(generator));
}